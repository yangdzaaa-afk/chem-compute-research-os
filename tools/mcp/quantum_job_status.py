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
    scheduler_sources = data.get("sources") if isinstance(data.get("sources"), list) else []
    for job in dict.fromkeys(job_ids):
        item: dict[str, Any] = {
            "job_id": job,
            "status": "unknown",
            "terminal_confirmed": False,
            "reason": "scheduler_evidence_unavailable",
        }
        if usable:
            item["snapshot_id"] = data.get("snapshot_id")
            item["observed_at"] = data.get("observed_at")
            item["source_observations"] = [
                dict(source)
                for source in scheduler_sources
                if isinstance(source, dict)
                and (str(source.get("source_id") or "").endswith(f":{job}")
                     or source.get("source_id") == "queue")
            ]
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
            if not isinstance(primary, dict):
                continue
            conflicts = []
            if allocation_job_id(primary) != job:
                conflicts.append({
                    "field": "job_id",
                    "values": {"requested": job, "job_detail": allocation_job_id(primary)},
                })
            if isinstance(account, dict):
                if allocation_job_id(account) != job:
                    conflicts.append(
                        {
                            "field": "job_id",
                            "values": {
                                "job_detail": allocation_job_id(primary),
                                "accounting": allocation_job_id(account),
                            },
                        }
                    )
                if _state(account) and _state(primary) and _state(account) != _state(primary):
                    conflicts.append(
                        {
                            "field": "state",
                            "values": {
                                "job_detail": _state(primary),
                                "accounting": _state(account),
                            },
                        }
                    )
                first_exit, second_exit = primary.get("ExitCode"), account.get("ExitCode")
                if first_exit and second_exit and first_exit != second_exit:
                    conflicts.append(
                        {
                            "field": "exit_code",
                            "values": {"job_detail": first_exit, "accounting": second_exit},
                        }
                    )
                first_dir, second_dir = primary.get("WorkDir"), account.get("WorkDir")
                if (
                    first_dir
                    and second_dir
                    and posixpath.normpath(str(first_dir)) != posixpath.normpath(str(second_dir))
                ):
                    conflicts.append(
                        {
                            "field": "workdir",
                            "values": {"job_detail": str(first_dir), "accounting": str(second_dir)},
                        }
                    )
                primary = {
                    **primary,
                    "JobState": _state(primary) or _state(account),
                    "ExitCode": first_exit or second_exit,
                    "WorkDir": first_dir or second_dir,
                }
            if conflicts:
                item["reason"] = "scheduler_observations_conflict"
                item["conflicts"] = [
                    {
                        **conflict,
                        "sources": [f"scontrol:{job}", f"sacct:{job}"],
                        "observed_at": data.get("observed_at"),
                        "source_observations": item["source_observations"],
                    }
                    for conflict in conflicts
                ]
                continue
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
        queue_rows = data.get("queue")
        if isinstance(queue_rows, dict):
            queue_rows = queue_rows.get("jobs")
        if isinstance(queue_rows, list):
            active_matches = [
                row
                for row in queue_rows
                if isinstance(row, dict)
                and str(row.get("job_id") or row.get("JobId") or row.get("JobID") or "") == job
                and str(row.get("state") or row.get("JobState") or row.get("State") or "")
                .strip()
                .upper()
                in _RUNNING | _PENDING
            ]
            raw_state = _state(primary)
            if active_matches and raw_state not in _RUNNING | _PENDING:
                item["reason"] = "scheduler_observations_conflict"
                item["conflicts"] = [
                    {
                        "field": "queue_state",
                        "sources": [f"scontrol:{job}", f"sacct:{job}", "queue"],
                        "observed_at": data.get("observed_at"),
                        "source_observations": item.get("source_observations", []),
                        "values": {
                            "terminal_source": raw_state,
                            "queue": [
                                str(row.get("state") or row.get("JobState") or row.get("State"))
                                for row in active_matches
                            ],
                        },
                    }
                ]
                continue
        raw, exit_code = _state(primary), str(primary.get("ExitCode") or "")
        queue_source = next(
            (
                source
                for source in item.get("source_observations", [])
                if source.get("source_id") == "queue"
            ),
            None,
        )
        if queue_source and queue_source.get("status") != "observed" and raw not in _RUNNING | _PENDING:
            item["reason"] = "scheduler_queue_observation_unavailable"
            item["missing_observations"] = [
                {
                    "source_id": "queue",
                    "status": queue_source.get("status"),
                    "failure_class": (queue_source.get("error") or {}).get("failure_class"),
                    "observed_at": queue_source.get("raw_completed_at"),
                }
            ]
            continue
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
    for item in observations:
        if item["reason"] in {
            "scheduler_observations_conflict",
            "scheduler_queue_observation_unavailable",
        }:
            item["recommended_recheck"] = {
                "read_only": True,
                "job_ids": [item["job_id"]],
                "commands": [
                    f"sacct -X -j {item['job_id']} --noheader --parsable2 --format=JobID,State,ExitCode,WorkDir",
                    f"scontrol show job {item['job_id']}",
                    f"squeue -h -j {item['job_id']} -o '%i|%T'",
                ],
                "max_attempts": 1,
            }
    if usable:
        result_metadata = {
            "snapshot_id": data.get("snapshot_id"),
            "observed_at": data.get("observed_at"),
            "target": data.get("target"),
            "source_observations": [dict(source) for source in scheduler_sources if isinstance(source, dict)],
        }
    else:
        result_metadata = {}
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
        **result_metadata,
        **({"job_id": job_ids[0]} if len(job_ids) == 1 else {}),
    }
