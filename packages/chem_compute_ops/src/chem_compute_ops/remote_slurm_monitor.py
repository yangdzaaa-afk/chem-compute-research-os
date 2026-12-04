"""Bounded read-only Slurm job snapshots for background monitoring."""

from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import UTC, datetime

from chem_compute_core.runtime_support import JsonDict, normalize_remote_target, quote_linux_args

from chem_compute_ops import remote_observation as remote_cluster

MAX_MONITORED_JOB_IDS = 100
_JOB_ID = re.compile(r"(?P<job>[0-9]{1,20})(?:_(?P<task>[0-9]{1,20}))?\Z")
_ACTIVE_STATES = {
    "CONFIGURING",
    "COMPLETING",
    "EXPEDITING",
    "LAUNCH_FAILED",
    "PENDING",
    "POWER_UP_NODE",
    "RECONFIG_FAIL",
    "REQUEUED",
    "REQUEUE_FED",
    "REQUEUE_HOLD",
    "RESIZING",
    "RESV_DEL_HOLD",
    "RUNNING",
    "SIGNALING",
    "SPECIAL_EXIT",
    "STAGE_OUT",
    "STOPPED",
    "SUSPENDED",
    "UPDATE_DB",
}
_TERMINAL_STATES = {
    "BOOT_FAIL",
    "CANCELLED",
    "COMPLETED",
    "DEADLINE",
    "FAILED",
    "NODE_FAIL",
    "OOM",
    "OUT_OF_MEMORY",
    "TIMEOUT",
}
_TRANSITION_STATES = {"PREEMPTED", "REVOKED"}
# These fields are supported by the configured cluster's sacct --helpformat.
# Array/heterogeneous identity is encoded in JobID; Restarts is unavailable on
# older Slurm installations and must not invalidate the accounting query.
_BASE_SACCT_FORMAT = (
    "JobID%64,JobIDRaw%64,JobName%64,State%64,ExitCode%16,NodeList%64,"
    "WorkDir%256,Submit%40,Start%40,End%40"
)
_SACCT_FORMAT = (
    _BASE_SACCT_FORMAT + ",User%64,Partition%64,ReqCPUS,AllocCPUS,ReqMem,"
    "ReqTRES%256,AllocTRES%256,NNodes,NTasks,Elapsed,ElapsedRaw,Timelimit,MaxRSS,TotalCPU"
)
_IDENTITY_FIELDS = (
    "SubmitTime",
    "StartTime",
    "EndTime",
    "Restarts",
    "RestartCnt",
    "ArrayJobId",
    "ArrayTaskId",
    "HetJobId",
    "HetJobOffset",
    "HetJobTask",
)
_NO_VALUE = {
    "", "4294967294", "4294967295", "NO_VAL", "NO_VAL64", "(NULL)", "UNKNOWN", "N/A",
}


def _allocation_epoch(row: JsonDict) -> str | None:
    """Return a stable identity for one scheduler allocation incarnation.

    Slurm can reuse an allocation ID when a job is requeued.  The scheduler's
    submission/start timestamps distinguish those incarnations. Only fields
    common to controller and accounting records participate: optional restart
    counters and numeric array allocation IDs must not change the identity
    when controller retention expires and accounting becomes the source.
    """
    identity = {
        name: str(row.get(name) or "").strip()
        for name in (
            "JobId",
            "SubmitTime",
            "StartTime",
        )
    }
    meaningful = {
        key: value
        for key, value in identity.items()
        if value and value.upper() not in _NO_VALUE
    }
    if not meaningful or not any(name in meaningful for name in ("SubmitTime", "StartTime")):
        return None
    digest = hashlib.sha256(
        json.dumps(meaningful, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return f"slurm-allocation:{digest}"


def _decorate_allocation(row: JsonDict | None) -> JsonDict | None:
    if row is None:
        return None
    decorated = dict(row)
    epoch = _allocation_epoch(decorated)
    if epoch is not None:
        decorated["allocation_epoch"] = epoch
    return decorated


def _execution_succeeded(execution: JsonDict) -> bool:
    if execution.get("stdout_truncated"):
        return False
    if execution.get("status") == "fixture":
        return True
    return execution.get("status") == "completed" and execution.get("exit_code") == 0


def _valid_job_ids(raw: object) -> list[str]:
    if not isinstance(raw, list) or not raw or len(raw) > MAX_MONITORED_JOB_IDS:
        raise ValueError("monitor_job_ids_required_or_invalid")
    job_ids = [str(value).strip() for value in raw]
    if len(set(job_ids)) != len(job_ids) or any(not _JOB_ID.fullmatch(value) for value in job_ids):
        raise ValueError("monitor_job_ids_invalid")
    return job_ids


def _state(row: JsonDict | None) -> str:
    if not isinstance(row, dict):
        return ""
    raw = str(row.get("JobState") or row.get("State") or "").strip().upper()
    if raw.endswith("+"):
        return ""
    if re.fullmatch(r"CANCELLED BY [0-9]+", raw):
        return "CANCELLED"
    return raw


def _canonical_job_record(row: JsonDict, job_id: str) -> JsonDict:
    record = dict(row)
    source_job_id = str(record.get("JobId") or record.get("JobID") or "")
    record["SchedulerJobId"] = str(record.get("JobIdRaw") or source_job_id)
    array = re.fullmatch(r"([0-9]+)_([0-9]+)", source_job_id)
    heterogeneous = re.fullmatch(r"([0-9]+)\+([0-9]+)", source_job_id)
    if array:
        record.update(ArrayJobId=array[1], ArrayTaskId=array[2])
    if heterogeneous:
        record.update(HetJobId=heterogeneous[1], HetJobOffset=heterogeneous[2])
    record["JobId"] = job_id
    return record


def _scontrol_row(stdout: str, job_id: str) -> JsonDict | None:
    requested_array = _JOB_ID.fullmatch(job_id)
    matches = []
    for row in remote_cluster.parse_scontrol_jobs(stdout):
        matches_id = str(row.get("JobId") or "") == job_id
        if requested_array and requested_array["task"] is not None:
            matches_id = matches_id or (
                str(row.get("ArrayJobId") or "") == requested_array["job"]
                and str(row.get("ArrayTaskId") or "") == requested_array["task"]
            )
        if matches_id:
            matches.append(_canonical_job_record(row, job_id))
    return matches[0] if len(matches) == 1 else None


def _sacct_rows(stdout: str, job_id: str) -> tuple[list[JsonDict], bool]:
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not lines:
        return [], False
    header = [name.strip() for name in lines[0].split("|")]
    if not any(name.lower() == "jobid" for name in header):
        return [], False
    identity_mapping = {
        "jobidraw": "JobIdRaw",
        "arrayjobid": "ArrayJobId",
        "arraytaskid": "ArrayTaskId",
        "hetjobid": "HetJobId",
        "hetjoboffset": "HetJobOffset",
        "hetjobtask": "HetJobTask",
        "submit": "SubmitTime",
        "start": "StartTime",
        "end": "EndTime",
        "restarts": "Restarts",
        "user": "User",
        "partition": "Partition",
        "reqcpus": "ReqCPUS",
        "alloccpus": "AllocCPUS",
        "reqmem": "ReqMem",
        "reqtres": "ReqTRES",
        "alloctres": "AllocTRES",
        "nnodes": "NNodes",
        "ntasks": "NTasks",
        "elapsed": "Elapsed",
        "elapsedraw": "ElapsedRaw",
        "timelimit": "Timelimit",
        "maxrss": "MaxRSS",
        "totalcpu": "TotalCPU",
    }
    metadata_by_id: dict[str, JsonDict] = {}
    valid_ids: set[str] = set()
    for line in lines[1:]:
        parts = line.split("|")
        if len(parts) != len(header):
            continue
        raw = {header[index].lower(): parts[index].strip() for index in range(len(header))}
        record_id = str(raw.get("jobid") or "")
        if record_id:
            valid_ids.add(record_id)
            metadata_by_id.setdefault(
                record_id,
                {
                    output: raw[input_name]
                    for input_name, output in identity_mapping.items()
                    if raw.get(input_name) not in (None, "")
                },
            )
    parsed_rows = remote_cluster.parse_sacct_jobs(stdout)
    parsed_rows = [
        {**row, **metadata_by_id.get(str(row.get("JobId") or ""), {})}
        for row in parsed_rows
        if str(row.get("JobId") or row.get("JobID") or "") in valid_ids
    ]
    exact_rows = [
        _canonical_job_record(row, job_id)
        for row in parsed_rows
        if str(row.get("JobId") or row.get("JobID") or "") == job_id
        or str(row.get("JobIdRaw") or "") == job_id
    ]
    child_rows = [
        row
        for row in parsed_rows
        if re.fullmatch(
            re.escape(job_id) + r"_[0-9]+",
            str(row.get("JobId") or row.get("JobID") or ""),
        )
    ]
    return exact_rows, bool(child_rows)


def _has_heterogeneous_identity(row: JsonDict) -> bool:
    for name in ("HetJobId", "HetJobOffset", "HetJobTask"):
        value = str(row.get(name) or "").strip().upper()
        if value and value not in _NO_VALUE:
            return True
    return False


def _is_array_parent(requested_job_id: str, row: JsonDict | None, has_child_rows: bool) -> bool:
    match = _JOB_ID.fullmatch(requested_job_id)
    if match is None or match.group("task") is not None:
        return False
    if has_child_rows:
        return True
    if row is None:
        return False
    array_id = str(row.get("ArrayJobId") or row.get("ArrayJobID") or "").strip()
    # A bare array ID addresses the complete array, even when scontrol shows
    # the concrete placeholder member carrying that same numeric job ID.
    return array_id == requested_job_id


def _identity_fields(row: JsonDict, *, source: str) -> JsonDict:
    if source == "scontrol":
        return {name: row[name] for name in _IDENTITY_FIELDS if name in row}
    return {name: row[name] for name in _IDENTITY_FIELDS if row.get(name) not in (None, "")}


def _source_record(
    *, source_id: str, execution: JsonDict, succeeded: bool
) -> JsonDict:
    record: JsonDict = {
        "source_id": source_id,
        "kind": "scheduler",
        "status": "observed" if succeeded else "failed",
        "execution_status": execution.get("status"),
        "exit_code": execution.get("exit_code"),
        "command_preview": execution.get("command_preview"),
    }
    if not succeeded:
        record["error"] = {
            "failure_class": str(
                execution.get("failure_class")
                or ("scheduler_output_truncated" if execution.get("stdout_truncated") else "")
                or ("scheduler_command_exit_nonzero" if execution.get("status") == "completed" else "scheduler_command_failed")
            )
        }
    return record


def _snapshot_status(sources: list[JsonDict]) -> str:
    successful = sum(source.get("status") == "observed" or bool(source.get("resolved_by")) for source in sources)
    if successful == len(sources):
        return "completed"
    return "partial" if successful else "failed"


def _observe_job(
    job_id: str,
    scontrol_stdout: str,
    sacct_stdout: str,
    *,
    scontrol_ok: bool,
    sacct_ok: bool,
) -> tuple[JsonDict | None, JsonDict | None, str | None]:
    controller = _scontrol_row(scontrol_stdout, job_id) if scontrol_ok else None
    account_rows, has_child_rows = _sacct_rows(sacct_stdout, job_id) if sacct_ok else ([], False)
    accounting = _decorate_allocation(account_rows[0]) if len(account_rows) == 1 else None

    if controller is not None and _has_heterogeneous_identity(controller):
        return None, accounting, "scheduler_heterogeneous_job_unsupported"
    if accounting is not None and _has_heterogeneous_identity(_identity_fields(accounting, source="sacct")):
        return None, accounting, "scheduler_heterogeneous_job_unsupported"
    if _is_array_parent(job_id, controller, False) or _is_array_parent(job_id, accounting, has_child_rows):
        return None, accounting, "scheduler_array_parent_unsupported"

    controller_state = _state(controller)
    accounting_state = _state(accounting)
    if controller is not None and controller_state in _ACTIVE_STATES:
        return _decorate_allocation(controller), accounting, None

    if controller is not None and controller_state == "PREEMPTED" and str(controller.get("Requeue") or "") == "0":
        return _decorate_allocation(controller), accounting, None

    if controller is not None and controller_state in _TRANSITION_STATES:
        return _decorate_allocation({
            **controller,
            "ObservedJobState": controller_state,
            "JobState": "UNKNOWN",
        }), accounting, "scheduler_terminal_state_unconfirmed"

    if controller is not None and controller_state in _TERMINAL_STATES:
        return _decorate_allocation(controller), accounting, None

    if controller is not None and controller_state not in (_ACTIVE_STATES | _TERMINAL_STATES):
        return _decorate_allocation({
            **controller,
            "ObservedJobState": controller.get("JobState", ""),
            "JobState": "UNKNOWN",
            **_identity_fields(controller, source="scontrol"),
        }), accounting, "scheduler_state_unknown"

    if len(account_rows) > 1:
        return None, None, "scheduler_job_duplicate"

    if accounting is not None and accounting_state in _ACTIVE_STATES:
        return accounting, accounting, None

    if accounting is not None and accounting_state in _TRANSITION_STATES:
        return _decorate_allocation({
            **accounting,
            "ObservedJobState": accounting_state,
            "JobState": "UNKNOWN",
        }), accounting, "scheduler_terminal_state_unconfirmed"

    if accounting_state in _TERMINAL_STATES:
        return accounting, accounting, None

    if controller is not None:
        return _decorate_allocation({
            **controller,
            "ObservedJobState": controller.get("JobState", ""),
            "JobState": "UNKNOWN",
            **_identity_fields(controller, source="scontrol"),
        }), accounting, "scheduler_state_unknown"
    if accounting is not None:
        return _decorate_allocation({
            **accounting,
            "ObservedJobState": accounting.get("JobState", ""),
            "JobState": "UNKNOWN",
            **_identity_fields(accounting, source="sacct"),
        }), accounting, "scheduler_state_unknown"
    if has_child_rows:
        return None, None, "scheduler_array_parent_unsupported"
    return None, None, "scheduler_job_not_found"


def remote_slurm_monitor_snapshot(arguments: JsonDict) -> JsonDict:
    """Observe only the requested Slurm allocations; never read job directories."""
    try:
        target = normalize_remote_target(str(arguments.get("target") or "").strip() or None)
        job_ids = _valid_job_ids(arguments.get("job_ids"))
        requested_timeout = arguments.get("timeout_seconds", 60)
        if type(requested_timeout) is not int or requested_timeout < 1:
            raise ValueError("monitor_timeout_seconds_invalid")
    except ValueError as exc:
        return {
            "status": "blocked",
            "target": None,
            "jobs": {"lookup_by_job": {}, "errors_by_job": {}, "accounting_by_job": {}},
            "sources": [],
            "transport_receipt": {"status": "blocked"},
            "blockers": [str(exc)],
            "can_promote_to_success": False,
        }

    observed_at = datetime.now(UTC).isoformat()
    sources: list[JsonDict] = []
    lookup: dict[str, JsonDict | None] = {}
    errors: dict[str, JsonDict] = {}
    accounting_by_job: dict[str, JsonDict | None] = {}
    fixture_mode = arguments.get("fixture_stdout") is not None
    deadline = time.monotonic() + requested_timeout

    def probe(command: str, tool_id: str) -> tuple[str, JsonDict]:
        remaining = deadline - time.monotonic()
        if not fixture_mode and remaining < 1:
            return "", {"status": "failed", "failure_class": "monitor_deadline_exceeded", "tool_id": tool_id}
        return remote_cluster.remote_text_or_fixture(
            {**arguments, "timeout_seconds": min(120, max(1, int(remaining)))},
            command, tool_id=tool_id, side_effect_level="P3_remote_probe",
        )

    command_prefix = ["env", "TZ=UTC"] if arguments.get("_scheduler_timezone") == "UTC" else []

    for job_id in job_ids:
        scontrol_command = quote_linux_args([*command_prefix, "scontrol", "show", "job", job_id, "-o"])
        scontrol_stdout, scontrol_execution = probe(scontrol_command, f"slurm-scontrol:{job_id}")
        scontrol_ok = _execution_succeeded(scontrol_execution)
        controller_row = _scontrol_row(scontrol_stdout, job_id) if scontrol_ok else None
        if controller_row is not None and (
            _has_heterogeneous_identity(controller_row)
            or _is_array_parent(job_id, controller_row, False)
        ):
            sacct_stdout = ""
            sacct_execution: JsonDict = {
                "status": "not_run",
                "failure_class": "unsupported_job_identity",
            }
        else:
            sacct_command = quote_linux_args(
                [*command_prefix, "sacct", "-j", job_id, f"--format={_SACCT_FORMAT}", "-P"]
            )
            sacct_stdout, sacct_execution = probe(sacct_command, f"slurm-sacct:{job_id}")
            if not _execution_succeeded(sacct_execution) and re.search(
                r"invalid (?:field|format)|unknown field", str(sacct_execution.get("stderr") or ""), re.I
            ):
                # Retain scheduler identity/state on older Slurm versions. The
                # omitted resource values remain explicitly unavailable.
                sacct_stdout, sacct_execution = probe(
                    quote_linux_args([*command_prefix, "sacct", "-j", job_id, f"--format={_BASE_SACCT_FORMAT}", "-P"]),
                    f"slurm-sacct:{job_id}",
                )
                sacct_execution["resource_fields_available"] = False
        sacct_ok = _execution_succeeded(sacct_execution)
        sources.extend(
            [
                _source_record(
                    source_id=f"scontrol:{job_id}",
                    execution=scontrol_execution,
                    succeeded=scontrol_ok,
                ),
                _source_record(
                    source_id=f"sacct:{job_id}",
                    execution=sacct_execution,
                    succeeded=sacct_ok,
                ),
            ]
        )

        selected, accounting, failure = _observe_job(
            job_id,
            scontrol_stdout,
            sacct_stdout,
            scontrol_ok=scontrol_ok,
            sacct_ok=sacct_ok,
        )
        lookup[job_id] = selected
        accounting_by_job[job_id] = accounting
        if (
            not failure and selected is not None and selected is accounting and sacct_ok
            and not scontrol_ok
            and re.search(r"\bInvalid job id specified\b", str(scontrol_execution.get("stderr") or ""), re.I)
        ):
            # Keep the failed command receipt, while treating the exact sacct
            # allocation as the successful fallback for an evicted job.
            sources[-2]["resolved_by"] = f"sacct:{job_id}"
        if failure:
            if failure == "scheduler_job_not_found":
                failed_source = next(
                    (source for source in sources[-2:] if source.get("status") == "failed"),
                    None,
                )
                if failed_source is not None:
                    failure = str(
                        (failed_source.get("error") or {}).get("failure_class")
                        or "scheduler_observation_failed"
                    )
            errors[job_id] = {"failure_class": failure}
        elif selected is None:
            failed_source = next(
                (source for source in sources[-2:] if source.get("status") == "failed"), None
            )
            if failed_source is not None:
                errors[job_id] = {
                    "failure_class": str(
                        (failed_source.get("error") or {}).get("failure_class")
                        or "scheduler_observation_failed"
                    )
                }

    status = _snapshot_status(sources)
    result: JsonDict = {
        "status": status,
        "snapshot_id": f"slurm-monitor:{observed_at}",
        "observed_at": observed_at,
        "target": target,
        "queue": {"jobs": [], "query": {"raw_match_count": 0, "parsed_job_count": 0}},
        "jobs": {
            "lookup_by_job": lookup,
            "errors_by_job": errors,
            "accounting_by_job": accounting_by_job,
        },
        "progress": [],
        "logs": [],
        "sources": sources,
        "warning_classes": [],
        "fatal_markers": [],
        "transport_receipt": {
            "status": status,
            "operation": "snapshot",
            "execution_location": "fixture" if fixture_mode else "remote_target",
            "transport": "fixture" if fixture_mode else "ssh_command",
            "target": target,
            "observed_at": observed_at,
        },
        "can_promote_to_success": False,
    }
    if status == "failed":
        result["error"] = {"failure_class": "slurm_monitor_sources_failed"}
    return result
