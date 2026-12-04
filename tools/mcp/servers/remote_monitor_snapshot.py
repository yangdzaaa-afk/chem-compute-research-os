from __future__ import annotations

import contextvars
import json
import posixpath
import re
import time
from datetime import UTC, datetime
from typing import Any

from chem_compute_core.monitor_snapshot import (
    MONITOR_PROGRESS_MAX_ITEM_BYTES,
    MonitorClockDomain,
    MonitorFatalMarker,
    MonitorImageObservation,
    MonitorJobObservations,
    MonitorLogObservation,
    MonitorNodeObservation,
    MonitorSnapshotReceipt,
    MonitorSnapshotStatus,
    MonitorSourceKind,
    MonitorSourceObservation,
    MonitorSourceStatus,
    MonitorWarningClass,
)
from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportMissingPolicy,
    TransportObservationError,
    TransportOperation,
    TransportPathDomain,
    TransportPathObservation,
    TransportPathStatus,
    TransportReceiptStatus,
)
from chem_compute_vasp.custodian_vasp_signatures import CUSTODIAN_VASP_ERROR_PATTERNS
from chem_compute_vasp.text_output import OUTCAR_ERROR_PATTERNS, STDERR_ERROR_PATTERNS
from chem_compute_vasp.walltime_monitor import (
    WALLTIME_RULE_ID,
    WALLTIME_RULE_VERSION,
    assess_walltime_budget,
    last_electronic_loop_seconds,
)
from chem_mcp_shared import (
    PROJECT_ROOT,
    REMOTE_PROJECT_ROOT,
    JsonDict,
    normalize_remote_target,
    optional_string,
    project_transport_receipt,
    quote_linux,
    remote_project_root_for_target,
    remote_read_path_blocker,
)

MONITOR_FRAME_PREFIX = "__CHEM_MONITOR_FRAME__"
MONITOR_FRAME_VERSION = "v1"
MONITOR_FRAME_MAX_PAYLOAD_BYTES = 16 * 1024 * 1024
MONITOR_MAX_JOB_IDS = 64
MONITOR_MAX_WORKDIRS = 32
# Keep the generated shell command below Windows' CreateProcess limit and leave
# room for the local Python/SSH wrapper. The input cardinality limit remains a
# separate safety bound; long paths are split into several bounded batches.
MONITOR_REMOTE_COMMAND_MAX_CHARS = 24_000
MONITOR_MAX_PARSER_WORKDIRS = 1
MONITOR_MAX_IMAGES_PER_WORKDIR = 32
MONITOR_TAIL_MAX_BYTES = 64 * 1024
MONITOR_PARSER_TEXT_MAX_BYTES = 256 * 1024
# Keep ordinary progress checks useful while avoiding a large repeated log tail
# in the model context.  Callers that need more history can still pass an
# explicit ``lines`` value within the existing upper bound.
DEFAULT_MONITOR_LINES = 32
MONITOR_FILE_SENTINEL = "__CHEM_MONITOR_FILE_END__"
MONITOR_PARSER_SCOPE_FAILURE_CLASS = "monitor_parser_files_require_one_workdir"
MONITOR_ROOT_PARSER_FILES = (
    ("INCAR", MONITOR_PARSER_TEXT_MAX_BYTES),
    ("runbook.md", 64 * 1024),
    ("neb.dat", 64 * 1024),
)
MONITOR_STRUCTURE_FILES = (
    ("POSCAR", 64 * 1024),
    ("CONTCAR", 64 * 1024),
)
MONITOR_IMAGE_PARSER_FILES = (
    ("POSCAR", 64 * 1024),
    ("CONTCAR", 64 * 1024),
    ("OSZICAR", 64 * 1024),
    ("OUTCAR", MONITOR_PARSER_TEXT_MAX_BYTES),
)
MONITOR_PROGRESS_TAIL_FIELDS = ("outcar_tail", "oszicar_tail", "vasp_err_tail")
MONITOR_WARNING_PATTERNS = (
    (
        "OMP_STACKSIZE_OVERRIDDEN",
        re.compile(r"\bOMP\s*:\s*Warning\s+#181\b", re.IGNORECASE),
    ),
    (
        "KMP_RUNTIME_WARNING",
        re.compile(r"\bKMP(?:_[A-Z0-9_]+)?\s*:\s*Warning\b", re.IGNORECASE),
    ),
)
_OUTCAR_FATAL_MARKERS = {marker for marker, _pattern in OUTCAR_ERROR_PATTERNS}
MONITOR_FATAL_PATTERNS = (
    *OUTCAR_ERROR_PATTERNS,
    *CUSTODIAN_VASP_ERROR_PATTERNS,
    *(
        (marker, pattern)
        for marker, pattern in STDERR_ERROR_PATTERNS
        if marker not in _OUTCAR_FATAL_MARKERS
    ),
)
MONITOR_FRAME_SOURCES = {
    "queue",
    "nodes",
    "partitions",
    "scontrol",
    "sacct",
    "progress",
    "log",
    "images",
    "parser_guard",
    "parser_file",
    "image_file",
    "convergence",
}
MONITOR_FRAME_STATUSES = {"observed", "missing", "failed", "not_applicable"}
SOURCE_KINDS = {
    "queue": MonitorSourceKind.QUEUE,
    "nodes": MonitorSourceKind.NODES,
    "partitions": MonitorSourceKind.PARTITIONS,
    "scontrol": MonitorSourceKind.JOB_DETAIL,
    "sacct": MonitorSourceKind.ACCOUNTING,
    "progress": MonitorSourceKind.VASP_PROGRESS,
    "log": MonitorSourceKind.LOG,
    "images": MonitorSourceKind.IMAGE_DISCOVERY,
    "parser_guard": MonitorSourceKind.TRANSPORT_PROTOCOL,
    "parser_file": MonitorSourceKind.LOG,
    "image_file": MonitorSourceKind.LOG,
    "convergence": MonitorSourceKind.VASP_PROGRESS,
    "protocol": MonitorSourceKind.TRANSPORT_PROTOCOL,
}


class MonitorFrameDecodeError(ValueError):
    def __init__(self, message: str, frames: list[JsonDict]) -> None:
        super().__init__(message)
        self.frames = tuple(dict(frame) for frame in frames)


def parse_remote_vasp_monitor_frames(stdout: str | bytes) -> list[JsonDict]:
    raw = stdout if isinstance(stdout, bytes) else stdout.encode("utf-8")
    offset = 0
    frames: list[JsonDict] = []
    while offset < len(raw):
        header_end = raw.find(b"\n", offset)
        if header_end < 0:
            raise MonitorFrameDecodeError("monitor frame header is not newline terminated", frames)
        try:
            header = raw[offset:header_end].removesuffix(b"\r").decode("ascii")
        except UnicodeDecodeError as exc:
            raise MonitorFrameDecodeError("monitor frame header must be ASCII", frames) from exc
        fields = header.split("|")
        if len(fields) != 9:
            raise MonitorFrameDecodeError("monitor frame header has an invalid field count", frames)
        prefix, version, source, key_hex, status, started_hex, completed_hex, failure_hex, size = (
            fields
        )
        if prefix != MONITOR_FRAME_PREFIX or version != MONITOR_FRAME_VERSION:
            raise MonitorFrameDecodeError("monitor frame prefix or version is invalid", frames)
        if source not in MONITOR_FRAME_SOURCES or status not in MONITOR_FRAME_STATUSES:
            raise MonitorFrameDecodeError("monitor frame source or status is invalid", frames)
        try:
            payload_size = int(size)
        except ValueError as exc:
            raise MonitorFrameDecodeError("monitor frame payload size is invalid", frames) from exc
        if payload_size < 0 or payload_size > MONITOR_FRAME_MAX_PAYLOAD_BYTES:
            raise MonitorFrameDecodeError("monitor frame payload exceeds its byte limit", frames)
        try:
            key = _decode_hex(key_hex, "key")
            started = _decode_hex(started_hex, "started_at")
            completed = _decode_hex(completed_hex, "completed_at")
            failure = _decode_hex(failure_hex, "failure_class")
        except ValueError as exc:
            raise MonitorFrameDecodeError(str(exc), frames) from exc
        if (status == "failed") != bool(failure):
            raise MonitorFrameDecodeError("monitor frame failure status and class disagree", frames)
        payload_start = header_end + 1
        payload_end = payload_start + payload_size
        if payload_end > len(raw):
            raise MonitorFrameDecodeError("monitor frame payload is truncated", frames)
        payload = raw[payload_start:payload_end].decode("utf-8", errors="replace")
        if raw[payload_end : payload_end + 2] == b"\r\n":
            offset = payload_end + 2
        elif raw[payload_end : payload_end + 1] == b"\n":
            offset = payload_end + 1
        else:
            raise MonitorFrameDecodeError("monitor frame payload delimiter is missing", frames)
        file_metadata: JsonDict = {}
        if source in {"parser_file", "image_file"}:
            try:
                key, payload, file_metadata = _decode_parser_file_frame(
                    key=key,
                    payload=payload,
                    status=status,
                )
            except ValueError as exc:
                raise MonitorFrameDecodeError(str(exc), frames) from exc
        frames.append(
            {
                "source": source,
                "key": key,
                "source_id": source if not key else f"{source}:{key}",
                "status": status,
                "raw_started_at": started or None,
                "raw_completed_at": completed or None,
                "failure_class": failure or None,
                "payload": payload,
                **file_metadata,
            }
        )
    return frames


def _decode_hex(value: str, field: str) -> str:
    try:
        return bytes.fromhex(value).decode("utf-8") if value else ""
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"monitor frame {field} is not valid UTF-8 hex") from exc


def _decode_parser_file_frame(
    *,
    key: str,
    payload: str,
    status: str,
) -> tuple[str, str, JsonDict]:
    fields = key.split("|")
    if len(fields) != 5 or fields[0] != "v1":
        raise ValueError("monitor parser-file key is invalid")
    requested_path = _decode_hex(fields[1], "parser_file_requested_path")
    resolved_path = _decode_hex(fields[2], "parser_file_resolved_path")
    try:
        full_size_bytes = int(fields[3])
    except ValueError as exc:
        raise ValueError("monitor parser-file size is invalid") from exc
    if full_size_bytes < 0 or fields[4] not in {"0", "1"}:
        raise ValueError("monitor parser-file size or truncation is invalid")
    truncated = fields[4] == "1"
    if not requested_path:
        raise ValueError("monitor parser-file requested path is empty")
    if status == "observed":
        if not resolved_path:
            raise ValueError("observed monitor parser files require a resolved path")
        if not payload.endswith(MONITOR_FILE_SENTINEL):
            raise ValueError("monitor parser-file payload sentinel is missing")
        payload = payload[: -len(MONITOR_FILE_SENTINEL)]
        observed_size = len(payload.encode("utf-8"))
        if full_size_bytes < observed_size or truncated != (full_size_bytes > observed_size):
            raise ValueError("monitor parser-file size and truncation disagree")
    else:
        payload = ""
    return (
        requested_path,
        payload,
        {
            "resolved_path": resolved_path or None,
            "full_size_bytes": full_size_bytes,
            "truncated": truncated,
        },
    )


def _validated_unique_strings(arguments: JsonDict, field: str) -> list[str]:
    values = [str(value) for value in arguments.get(field) or []]
    max_items = MONITOR_MAX_JOB_IDS if field == "job_ids" else MONITOR_MAX_WORKDIRS
    if any(not value.strip() for value in values):
        raise ValueError(f"{field} cannot contain empty values")
    if len(values) != len(set(values)):
        raise ValueError(f"{field} must contain unique values")
    if len(values) > max_items:
        raise ValueError(f"{field} can contain at most {max_items} values")
    return values


def _monitor_request_batches(
    job_ids: list[str],
    workdirs: list[str],
    lines: int,
    *,
    include_parser_files: bool,
    include_structure_files: bool = False,
    include_convergence_evidence: bool = False,
) -> list[tuple[list[str], list[str]]]:
    """Pack monitor inputs into command-size-bounded remote batches."""
    items = [("job_id", value) for value in job_ids] + [("workdir", value) for value in workdirs]
    if not items:
        return [([], [])]

    batches: list[tuple[list[str], list[str]]] = []
    batch_job_ids: list[str] = []
    batch_workdirs: list[str] = []

    def command_size(candidate_job_ids: list[str], candidate_workdirs: list[str]) -> int:
        return (
            len(
                build_remote_vasp_monitor_snapshot_script(
                    candidate_job_ids,
                    candidate_workdirs,
                    lines,
                    include_parser_files=include_parser_files,
                    include_structure_files=include_structure_files,
                    include_convergence_evidence=include_convergence_evidence,
                )
            )
            + 128
        )

    for kind, value in items:
        candidate_job_ids = [*batch_job_ids]
        candidate_workdirs = [*batch_workdirs]
        if kind == "job_id":
            candidate_job_ids.append(value)
        else:
            candidate_workdirs.append(value)
        if (batch_job_ids or batch_workdirs) and (
            (include_parser_files and len(candidate_workdirs) > MONITOR_MAX_PARSER_WORKDIRS)
            or command_size(candidate_job_ids, candidate_workdirs)
            > MONITOR_REMOTE_COMMAND_MAX_CHARS
        ):
            batches.append((batch_job_ids, batch_workdirs))
            batch_job_ids = []
            batch_workdirs = []
            if kind == "job_id":
                batch_job_ids.append(value)
            else:
                batch_workdirs.append(value)
        else:
            batch_job_ids = candidate_job_ids
            batch_workdirs = candidate_workdirs
    batches.append((batch_job_ids, batch_workdirs))
    return batches


def _merge_monitor_executions(executions: list[JsonDict]) -> JsonDict:
    """Merge per-batch transport receipts without hiding a failed batch."""
    if not executions:
        return {"status": "failed", "failure_class": "monitor_batch_missing"}
    statuses = [_transport_status(execution.get("status")) for execution in executions]
    if all(status == TransportReceiptStatus.COMPLETED for status in statuses):
        status = (
            "fixture"
            if all(execution.get("status") == "fixture" for execution in executions)
            else "completed"
        )
    elif any(status == TransportReceiptStatus.BLOCKED for status in statuses):
        status = "blocked"
    elif any(
        status in {TransportReceiptStatus.COMPLETED, TransportReceiptStatus.PARTIAL}
        for status in statuses
    ):
        status = "partial"
    else:
        status = "failed"
    merged: JsonDict = {
        "status": status,
        "tool_id": executions[0].get("tool_id", "remote-vasp-monitor-snapshot"),
        "batch_count": len(executions),
        "stdout_truncated": any(bool(item.get("stdout_truncated")) for item in executions),
        "stderr_truncated": any(bool(item.get("stderr_truncated")) for item in executions),
    }
    for field in ("client_workdir", "target"):
        value = next((item.get(field) for item in executions if item.get(field)), None)
        if value is not None:
            merged[field] = value
    stderr = "\n".join(str(item.get("stderr") or "") for item in executions).strip()
    if stderr:
        merged["stderr"] = stderr[-MONITOR_TAIL_MAX_BYTES:]
    failure_class = next(
        (str(item.get("failure_class")) for item in executions if item.get("failure_class")),
        None,
    )
    if failure_class:
        merged["failure_class"] = failure_class
    return merged


_MONITOR_ROOT: contextvars.ContextVar[str] = contextvars.ContextVar(
    "chem_compute_monitor_root", default=REMOTE_PROJECT_ROOT
)


def remote_vasp_monitor_snapshot(arguments: JsonDict) -> JsonDict:
    explicit_root = optional_string(arguments.get("remote_root"))
    configured_root, root_error = remote_project_root_for_target(
        optional_string(arguments.get("target"))
    )
    root = explicit_root or configured_root or ""
    if explicit_root:
        root_error = None
    if root_error:
        root = ""
    token = _MONITOR_ROOT.set(root)
    try:
        return _remote_vasp_monitor_snapshot(arguments)
    finally:
        _MONITOR_ROOT.reset(token)


def _remote_vasp_monitor_snapshot(arguments: JsonDict) -> JsonDict:
    from servers import remote_cluster as cluster

    timeout_seconds = arguments.get("timeout_seconds", 60)
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 300:
        raise ValueError("monitor_timeout_seconds_out_of_range")
    deadline = time.monotonic() + timeout_seconds
    deadline_exceeded = False
    requested_target = optional_string(arguments.get("target"))
    try:
        target = normalize_remote_target(requested_target)
    except ValueError as exc:
        if arguments.get("fixture_stdout") is not None and not requested_target:
            target = "fixture"
        elif str(exc).startswith("remote_target_not_configured"):
            return {
                "status": "blocked",
                "target": None,
                "blockers": ["remote_target_not_configured"],
                "sources": [],
                "queue": {"jobs": []},
                "nodes": [],
                "jobs": {},
                "progress": [],
                "logs": [],
                "images": [],
                "warning_classes": [],
                "fatal_markers": [],
                "can_promote_to_success": False,
            }
        else:
            raise
    job_ids = _validated_unique_strings(arguments, "job_ids")
    workdirs = _validated_unique_strings(arguments, "workdirs")
    walltime_minimum_loops = arguments.get("walltime_minimum_loops", 10)
    if type(walltime_minimum_loops) is not int or not 1 <= walltime_minimum_loops <= 100:
        raise ValueError("walltime_minimum_loops_out_of_range")
    queue_workdir_prefix = optional_string(arguments.get("queue_workdir_prefix"))
    include_parser_files = bool(arguments.get("include_parser_files", False))
    parser_scope_failure: str | None = None
    if include_parser_files and not workdirs:
        parser_scope_failure = MONITOR_PARSER_SCOPE_FAILURE_CLASS
        include_parser_files = False
    include_structure_files = bool(arguments.get("include_structure_files", False))
    include_convergence_evidence = bool(arguments.get("include_convergence_evidence", False))
    observed_at = datetime.now(UTC)
    blockers: dict[str, str] = {}
    transport_workdirs = list(workdirs)
    if arguments.get("fixture_stdout") is None:
        blockers = {
            workdir: blocker
            for workdir in workdirs
            if (blocker := remote_read_path_blocker(workdir, remote_root=_MONITOR_ROOT.get()))
            is not None
        }
        transport_workdirs = [workdir for workdir in workdirs if workdir not in blockers]
        if blockers and not transport_workdirs and not job_ids:
            return _blocked_snapshot(target=target, observed_at=observed_at, blockers=blockers)
        run_snapshot_process = getattr(  # noqa: B009 - preserve the monkeypatch seam
            cluster, "run_remote_snapshot_process"
        )
        monitor_lines = int(arguments.get("lines") or DEFAULT_MONITOR_LINES)
        executions: list[JsonDict] = []
        batch_outputs: list[str | bytes] = []
        for batch_index, (batch_job_ids, batch_workdirs) in enumerate(_monitor_request_batches(
            job_ids,
            transport_workdirs,
            monitor_lines,
            include_parser_files=include_parser_files,
            include_structure_files=include_structure_files,
            include_convergence_evidence=include_convergence_evidence,
        )):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                deadline_exceeded = True
                executions.append({"status": "failed", "failure_class": "monitor_deadline_exceeded"})
                break
            batch_execution = run_snapshot_process(
                target=target,
                remote_command="bash -lc "
                + quote_linux(
                    build_remote_vasp_monitor_snapshot_script(
                        batch_job_ids,
                        batch_workdirs,
                        monitor_lines,
                        include_parser_files=include_parser_files,
                        include_structure_files=include_structure_files,
                        include_convergence_evidence=include_convergence_evidence,
                        include_shared_sources=batch_index == 0,
                        source_timeout_seconds=min(5, remaining),
                    )
                ),
                timeout_seconds=remaining,
                tool_id="remote-vasp-monitor-snapshot",
                side_effect_level="P3_remote_read",
                observed_at=observed_at,
                preserve_stdout_bytes=True,
            )
            raw_stdout = batch_execution.pop("_stdout_bytes", None)
            batch_outputs.append(
                raw_stdout
                if isinstance(raw_stdout, bytes)
                else str(batch_execution.get("stdout") or "")
            )
            executions.append(batch_execution)
            if time.monotonic() >= deadline:
                deadline_exceeded = True
        execution = _merge_monitor_executions(executions)
    else:
        batch_outputs = [str(arguments.get("fixture_stdout") or "")]
        execution = {
            "status": "fixture",
            "tool_id": "remote-vasp-monitor-snapshot",
            "batch_count": 1,
            "stdout_truncated": False,
            "stderr_truncated": False,
        }
        executions = [execution]
    frames: list[JsonDict] = []
    for batch_number, stdout in enumerate(batch_outputs, 1):
        try:
            frames.extend(parse_remote_vasp_monitor_frames(stdout))
        except MonitorFrameDecodeError as exc:
            frames.extend(exc.frames)
            frames.append(
                {
                    "source": "protocol",
                    "key": str(batch_number),
                    "source_id": (
                        "monitor_frame_decoder"
                        if len(batch_outputs) == 1
                        else f"monitor_frame_decoder:{batch_number}"
                    ),
                    "status": "failed",
                    "raw_started_at": None,
                    "raw_completed_at": None,
                    "failure_class": "monitor_frame_protocol_error",
                    "payload": "",
                }
            )
    if parser_scope_failure is not None:
        frames.append(
            {
                "source": "parser_guard",
                "key": "scope",
                "source_id": "parser_guard:scope",
                "status": "failed",
                "raw_started_at": None,
                "raw_completed_at": None,
                "failure_class": parser_scope_failure,
                "payload": "",
            }
        )
    for workdir, blocker in blockers.items():
        for source in ("progress", "images"):
            frames.append(
                {
                    "source": source,
                    "key": workdir,
                    "source_id": f"{source}:{workdir}",
                    "status": "failed",
                    "raw_started_at": None,
                    "raw_completed_at": None,
                    "failure_class": blocker,
                    "payload": "",
                }
            )
        if include_parser_files or include_structure_files:
            frames.append(
                {
                    "source": "parser_guard",
                    "key": workdir,
                    "source_id": f"parser_guard:{workdir}",
                    "status": "failed",
                    "raw_started_at": None,
                    "raw_completed_at": None,
                    "failure_class": blocker,
                    "payload": "",
                }
            )
    frames = _ensure_frame_coverage(frames, job_ids=job_ids, workdirs=workdirs)
    if deadline_exceeded:
        for frame in frames:
            if frame.get("failure_class") == "monitor_source_missing":
                frame["failure_class"] = "monitor_deadline_exceeded"
    for frame in frames:
        if (
            frame["source"] == "scontrol"
            and frame["status"] == "failed"
            and str(frame["payload"]).strip() == "slurm_load_jobs error: Invalid job id specified"
        ):
            # Slurm may purge the live record while sacct retains the allocation.
            frame.update(status="missing", failure_class=None)
    is_fixture = execution.get("status") == "fixture"
    receipt_status = _transport_status(execution.get("status"))
    if (
        receipt_status in {TransportReceiptStatus.FAILED, TransportReceiptStatus.BLOCKED}
        or execution.get("stdout_truncated")
        or any(
            _transport_status(item.get("status")) == TransportReceiptStatus.FAILED
            for item in executions
        )
    ) and any(frame.get("status") == "observed" for frame in frames):
        failure_class = str(execution.get("failure_class") or "").strip()
        frames.append(
            {
                "source": "protocol",
                "key": "transport",
                "source_id": "monitor_transport",
                "status": "failed",
                "raw_started_at": None,
                "raw_completed_at": None,
                "failure_class": failure_class or "remote_monitor_transport_failed",
                "payload": "",
            }
        )
        receipt_status = TransportReceiptStatus.PARTIAL
    result = _project_monitor_snapshot(
        cluster=cluster, target=target, observed_at=observed_at, frames=frames,
        execution=execution, receipt_status=receipt_status, blockers=blockers,
        job_ids=job_ids, is_fixture=is_fixture, queue_workdir_prefix=queue_workdir_prefix,
        walltime_minimum_loops=walltime_minimum_loops,
        include_convergence_evidence=include_convergence_evidence,
    )
    result["deadline_exceeded"] = deadline_exceeded
    result["timeout_seconds"] = timeout_seconds
    result["tasks"] = _monitor_task_results(frames, workdirs)
    return result


def _monitor_task_results(frames: list[JsonDict], workdirs: list[str]) -> list[JsonDict]:
    results = []
    for workdir in workdirs:
        task_frames = [frame for frame in frames if frame["key"] == workdir
                       or str(frame["key"]).startswith(workdir.rstrip("/") + "/")]
        errors = [frame for frame in task_frames if frame["status"] == "failed"]
        timed_out = any(frame.get("failure_class") in {
            "monitor_deadline_exceeded", "monitor_source_timeout"
        } for frame in errors)
        observed = any(frame["status"] == "observed" for frame in task_frames)
        status = ("partial" if observed else "timeout" if timed_out else "failed") if errors else "succeeded"
        results.append({"workdir": workdir, "status": status,
                        "timed_out": timed_out,
                        "errors": [{"source_id": frame["source_id"],
                                    "failure_class": frame.get("failure_class")} for frame in errors]})
    return results


def _project_monitor_snapshot(*, cluster, target, observed_at, frames, execution,
                              receipt_status, blockers, job_ids, is_fixture,
                              queue_workdir_prefix, walltime_minimum_loops,
                              include_convergence_evidence):
    topology: dict[str, list[str]] = {}
    queue_raw_jobs: list[JsonDict] = []
    queue_parse_failures: list[str] = []
    raw_nodes: list[JsonDict] = []
    for frame in frames:
        if frame["status"] != "observed":
            continue
        if frame["source"] == "queue":
            queue_payload = str(frame["payload"] or "")
            parsed_jobs, parse_failures = cluster.parse_squeue_rows_with_diagnostics(queue_payload)
            queue_raw_jobs.extend(parsed_jobs)
            queue_parse_failures.extend(parse_failures)
        elif frame["source"] == "nodes":
            raw_nodes.extend(cluster.parse_sinfo_rows(frame["payload"]))
        elif frame["source"] == "partitions":
            topology.update(cluster.parse_partition_topology(frame["payload"]))
    deduped_queue_jobs = _dedupe_queue_jobs(queue_raw_jobs)
    if queue_parse_failures:
        frames.append({
            "source": "protocol", "key": "queue", "source_id": "monitor_queue_parser",
            "status": "failed", "raw_started_at": None, "raw_completed_at": None,
            "failure_class": "monitor_queue_parse_incomplete", "payload": "",
        })
    queue_jobs = _filter_queue_jobs(
        deduped_queue_jobs,
        workdir_prefix=queue_workdir_prefix,
    )
    try:
        nodes = _node_observations(cluster, raw_nodes, topology)
    except (TypeError, ValueError):
        _mark_observed_frames_failed(
            frames,
            source="nodes",
            failure_class="monitor_nodes_projection_failed",
        )
        nodes = ()
    try:
        jobs = _job_observations(cluster, frames, job_ids)
    except (TypeError, ValueError):
        _mark_observed_frames_failed(
            frames,
            source_ids={f"scontrol:{job_id}" for job_id in job_ids}
            | {f"sacct:{job_id}" for job_id in job_ids},
            failure_class="monitor_jobs_projection_failed",
        )
        jobs = MonitorJobObservations(
            requested_job_ids=tuple(job_ids),
            lookup_by_job={job_id: None for job_id in job_ids},
            errors_by_job={
                job_id: TransportObservationError(
                    failure_class="monitor_jobs_projection_failed",
                    message="job detail projection failed",
                    retryable=False,
                )
                for job_id in job_ids
            },
            accounting_by_job={job_id: None for job_id in job_ids},
        )
    try:
        progress = _progress_observations(cluster, frames, transport_capped=not is_fixture)
    except (TypeError, ValueError):
        _mark_observed_frames_failed(
            frames,
            source="progress",
            failure_class="monitor_progress_projection_failed",
        )
        progress = ()
    try:
        logs = _log_observations(frames, transport_capped=not is_fixture)
    except (TypeError, ValueError):
        _mark_observed_frames_failed(
            frames,
            source_ids={
                str(frame["source_id"])
                for frame in frames
                if frame.get("source") in {"log", "parser_file", "image_file"}
            },
            failure_class="monitor_logs_projection_failed",
        )
        logs = ()
    try:
        images = _image_observations(frames)
    except (TypeError, ValueError):
        _mark_observed_frames_failed(
            frames,
            source="images",
            failure_class="monitor_images_projection_failed",
        )
        images = ()
    # Queue, node and partition queries repeat in every batch. Project all
    # their rows above, and report a single source receipt per shared query.
    source_frames: dict[str, JsonDict] = {}
    for frame in frames:
        source_id = str(frame["source_id"])
        if source_id not in source_frames or frame["status"] == "observed":
            source_frames[source_id] = frame
    sources_list = []
    for frame in source_frames.values():
        source = _source_observation(frame)
        job_id = source.source_id.removeprefix("scontrol:")
        # Slurm routinely evicts finished jobs from scontrol. A unique exact
        # allocation from sacct satisfies this lookup while retaining the raw
        # missing-source receipt; genuine command failures remain partial.
        if (
            source.source_id.startswith("scontrol:")
            and source.status == MonitorSourceStatus.MISSING
            and job_id not in jobs.errors_by_job
            and (jobs.lookup_by_job.get(job_id) or {}).get("detail_source") == "sacct"
        ):
            source = source.model_copy(update={
                "required": False,
                "limitations": (*source.limitations, "resolved_by_exact_sacct"),
            })
        sources_list.append(source)
    sources = tuple(sources_list)
    all_logs = tuple([*logs, *(log for image in images for log in image.logs)])
    warnings, fatals = _classify_markers(all_logs, progress)
    warnings = (
        *warnings,
        *_walltime_budget_warnings(
            jobs,
            progress,
            minimum_electronic_loops=walltime_minimum_loops,
        ),
    )
    parser_path_observations = tuple(
        _parser_file_log_observation(frame).path_observation
        for frame in frames
        if frame["source"] in {"parser_file", "image_file"}
    )
    path_observations = tuple(
        [
            *_progress_paths(progress),
            *(log.path_observation for log in logs if log.source_ref.startswith("log:")),
            *[
                _path(
                    workdir,
                    "vasp_workdir",
                    status=TransportPathStatus.FAILED,
                    missing_policy=TransportMissingPolicy.REPORT,
                    failure_class=blocker,
                )
                for workdir, blocker in blockers.items()
            ],
        ]
        + [image.workdir_observation for image in images]
        + [*parser_path_observations]
    )
    transport = project_transport_receipt(
        execution,
        operation=TransportOperation.SNAPSHOT,
        execution_location=TransportExecutionLocation.FIXTURE
        if is_fixture
        else TransportExecutionLocation.REMOTE_TARGET,
        transport=TransportKind.FIXTURE if is_fixture else TransportKind.SSH_COMMAND,
        target=target,
        client_workdir=None if is_fixture else str(execution.get("client_workdir") or PROJECT_ROOT),
        observations=path_observations,
        observed_at=observed_at,
        receipt_status=receipt_status,
        limitations=("bounded_monitor_batches",),
    )["transport_receipt"]
    snapshot = MonitorSnapshotReceipt(
        snapshot_id=f"monitor-snapshot:{observed_at.isoformat()}",
        observed_at=observed_at,
        target=target,
        status=_snapshot_status(receipt_status, sources, path_observations),
        transport_receipt=transport,
        sources=sources,
        queue={
            "jobs": queue_jobs,
            "completeness": "partial" if queue_parse_failures or execution.get("stdout_truncated") else (
                "complete" if any(frame["source"] == "queue" and frame["status"] == "observed"
                                  for frame in frames) else "unknown"
            ),
            "query": {
                "raw_match_count": len(deduped_queue_jobs) + len(set(queue_parse_failures)),
                "parsed_job_count": len(deduped_queue_jobs),
                "filtered_job_count": len(queue_jobs),
                "parse_failure_count": len(queue_parse_failures),
                "workdir_prefix": queue_workdir_prefix,
            },
            "parse_failures": queue_parse_failures,
        },
        partition_topology=topology,
        nodes=nodes,
        jobs=jobs,
        progress=progress,
        logs=logs,
        images=images,
        warning_classes=warnings,
        fatal_markers=fatals,
    )
    result = snapshot.model_dump(mode="json")
    if include_convergence_evidence:
        evidence = {}
        for frame in frames:
            if frame["source"] == "convergence" and frame["status"] == "observed":
                try:
                    value = json.loads(frame["payload"])
                    if isinstance(value, dict) and value.get("workdir") == frame["key"]:
                        evidence[frame["key"]] = value
                except (ValueError, TypeError):
                    continue
        result["convergence_evidence"] = evidence
    return result


def build_remote_vasp_monitor_snapshot_script(
    job_ids: list[str],
    workdirs: list[str],
    lines: int,
    *,
    include_parser_files: bool = False,
    include_structure_files: bool = False,
    include_convergence_evidence: bool = False,
    include_shared_sources: bool = True,
    source_timeout_seconds: float = 5,
) -> str:
    from servers import remote_cluster as cluster

    lines = max(1, min(lines, 500))
    commands = [
        _emit_command(
            "queue",
            "",
            "monitor_queue_command_failed",
            "squeue -h -o '%i|%P|%j|%u|%T|%M|%D|%R|%Z'",
        ),
        _emit_command(
            "nodes",
            "",
            "monitor_nodes_command_failed",
            "sinfo -h -N -o '%N|%t|%c|%C|%E'",
        ),
        _emit_command(
            "partitions",
            "",
            "monitor_partitions_command_failed",
            "scontrol show partition -o",
        ),
    ]
    if not include_shared_sources:
        commands = []
    job_commands = []
    for job_id in job_ids:
        job_commands.extend(
            [
                _emit_command(
                    "scontrol",
                    job_id,
                    "scheduler_job_lookup_failed",
                    f"scontrol show job {quote_linux(job_id)} -o",
                ),
                _emit_command(
                    "sacct",
                    job_id,
                    "scheduler_accounting_lookup_failed",
                    "sacct -j "
                    + quote_linux(job_id)
                    + " --format=JobID,JobName,State,ExitCode,NodeList,WorkDir,Start,Submit,AllocCPUS,AllocTRES,ElapsedRaw,NTasks,TotalCPU,MaxRSS --units=M -P",
                ),
            ]
        )
    for workdir in workdirs:
        if include_structure_files:
            commands.append(_guarded_structure_file_frames_script(workdir))
        commands.append(
            _emit_command(
                "progress",
                workdir,
                "remote_vasp_progress_failed",
                cluster.build_remote_vasp_progress_script(
                    [workdir],
                    lines,
                    remote_root=_MONITOR_ROOT.get(),
                    include_loop_timing=True,
                ),
            )
        )
        commands.append(
            _emit_command(
                "images",
                workdir,
                "remote_neb_image_discovery_failed",
                _guarded_image_script(workdir),
            )
        )
        for name in ("OUTCAR", "OSZICAR", "vasp.err"):
            commands.append(
                _emit_command(
                    "log",
                    posixpath.join(workdir, name),
                    "remote_log_tail_failed",
                    _guarded_tail_script(workdir, name, lines),
                )
            )
        if include_parser_files:
            commands.append(_guarded_root_parser_file_frames_script(workdir))
            commands.append(_guarded_image_parser_file_frames_script(workdir))
        if include_convergence_evidence:
            from chem_compute_vasp.monitor_convergence import remote_convergence_program

            command = "\n".join([
                *_guarded_workdir_prefix(workdir),
                "if command -v python3 >/dev/null 2>&1; then",
                f"  python3 -c {quote_linux(remote_convergence_program())} {quote_linux(workdir)}",
                "else",
                "  printf '%s\\n' " + quote_linux(json.dumps({
                    "schema": "chem.compute.vasp.monitor-convergence.v1", "workdir": workdir,
                    "status": "unknown", "blocker": "remote_python3_unavailable",
                })),
                "fi",
            ])
            commands.append(_emit_command("convergence", workdir, "convergence_evidence_unavailable", command))
    commands.extend(job_commands)
    return "\n".join(
        [
            "set +e",
            "export LC_ALL=C",
            "hex_text() { printf '%s' \"$1\" | od -An -v -tx1 | tr -d ' \\n'; }",
            "emit_monitor_frame() {",
            "  source=$1; key=$2; failure_class=$3; shift 3",
            "  started=$(date -u +%Y-%m-%dT%H:%M:%SZ)",
            '  if command -v timeout >/dev/null 2>&1; then',
            f'    payload=$(timeout --kill-after=1s {source_timeout_seconds:.3f}s "$@" 2>&1); rc=$?',
            '  else payload=$("$@" 2>&1); rc=$?; fi',
            "  completed=$(date -u +%Y-%m-%dT%H:%M:%SZ)",
            '  if [ "$rc" -eq 0 ]; then status=observed; failure=; '
            'elif [ "$rc" -eq 44 ]; then status=missing; failure=; '
            'elif [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then status=failed; failure=monitor_source_timeout; '
            "else status=failed; failure=$failure_class; fi",
            "  size=$(printf '%s' \"$payload\" | wc -c | tr -d ' ')",
            "  printf '__CHEM_MONITOR_FRAME__|v1|%s|%s|%s|%s|%s|%s|%s\\n' "
            '"$source" "$(hex_text "$key")" "$status" '
            '"$(hex_text "$started")" "$(hex_text "$completed")" '
            '"$(hex_text "$failure")" "$size"',
            "  printf '%s\\n' \"$payload\"",
            "}",
            *commands,
        ]
    )


def _dedupe_queue_jobs(jobs: list[JsonDict]) -> list[JsonDict]:
    """Deduplicate repeated scheduler rows produced by bounded monitor batches."""

    result: list[JsonDict] = []
    seen: set[str] = set()
    for job in jobs:
        job_id = str(job.get("job_id") or "").strip()
        key = (
            f"job:{job_id}"
            if job_id
            else "row:"
            + "|".join(str(job.get(field) or "") for field in ("user", "name", "state", "workdir"))
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(job)
    return result


def _filter_queue_jobs(
    jobs: list[JsonDict],
    *,
    workdir_prefix: str | None,
) -> list[JsonDict]:
    if not workdir_prefix:
        return jobs
    prefix = workdir_prefix.rstrip("/") or "/"
    return [
        job
        for job in jobs
        if (workdir := str(job.get("workdir") or "")) == prefix or workdir.startswith(prefix + "/")
    ]


def _emit_command(source: str, key: str, failure_class: str, command: str) -> str:
    return " ".join(
        [
            "emit_monitor_frame",
            quote_linux(source),
            quote_linux(key),
            quote_linux(failure_class),
            "bash",
            # The outer SSH shell has already loaded the cluster environment.
            # Re-running login profiles for every small read can dominate a batch.
            "-c",
            quote_linux(command),
        ]
    )


def _guarded_workdir_prefix(workdir: str) -> list[str]:
    return [
        f"requested_root={quote_linux(_MONITOR_ROOT.get())}",
        f"requested_workdir={quote_linux(workdir)}",
        'resolved_root=$(readlink -f -- "$requested_root") || exit 45',
        'resolved_workdir=$(readlink -f -- "$requested_workdir") || exit 44',
        'case "$resolved_workdir" in "$resolved_root"|"$resolved_root"/*) ;; *) exit 45 ;; esac',
        '[ -d "$resolved_workdir" ] || exit 44',
    ]


def _guarded_tail_script(workdir: str, name: str, lines: int) -> str:
    return "\n".join(
        [
            *_guarded_workdir_prefix(workdir),
            f'file="$resolved_workdir/{name}"',
            '[ -f "$file" ] || exit 44',
            f'tail -n {lines} -- "$file" | tail -c {MONITOR_TAIL_MAX_BYTES}',
        ]
    )


def _guarded_image_script(workdir: str) -> str:
    return "\n".join(
        [
            *_guarded_workdir_prefix(workdir),
            "find \"$resolved_workdir\" -mindepth 1 -maxdepth 1 -type d -printf '%f\\n' "
            "| awk '/^[0-9]+$/' | sort -V",
        ]
    )


def _guarded_root_parser_file_frames_script(workdir: str) -> str:
    return _guarded_parser_file_frames_script(
        workdir,
        source="parser_file",
        file_specs=MONITOR_ROOT_PARSER_FILES,
        image_loop=False,
    )


def _guarded_image_parser_file_frames_script(workdir: str) -> str:
    return _guarded_parser_file_frames_script(
        workdir,
        source="image_file",
        file_specs=MONITOR_IMAGE_PARSER_FILES,
        image_loop=True,
    )


def _guarded_structure_file_frames_script(workdir: str) -> str:
    return _guarded_parser_file_frames_script(
        workdir,
        source="parser_file",
        file_specs=MONITOR_STRUCTURE_FILES,
        image_loop=False,
        stable_read=True,
    )


def _guarded_parser_file_frames_script(
    workdir: str,
    *,
    source: str,
    file_specs: tuple[tuple[str, int], ...],
    image_loop: bool,
    stable_read: bool = False,
) -> str:
    spec_words = " ".join(quote_linux(f"{name}:{limit}") for name, limit in file_specs)
    if stable_read:
        capture_command = quote_linux(
            "before=$(stat -c '%s:%y' -- \"$1\") || exit 46; "
            '[ "${before%%:*}" = "$3" ] || exit 46; '
            'head -c "$2" -- "$1" || exit 46; '
            "after=$(stat -c '%s:%y' -- \"$1\") || exit 46; "
            '[ "$before" = "$after" ] || exit 46; '
            f"printf {quote_linux(MONITOR_FILE_SENTINEL)}"
        )
        capture_arguments = ' "$resolved_file" "$limit" "$size"'
    else:
        capture_command = quote_linux(
            f'tail -c "$2" -- "$1" && printf {quote_linux(MONITOR_FILE_SENTINEL)}'
        )
        capture_arguments = ' "$resolved_file" "$limit"'
    lines = [*_guarded_workdir_prefix(workdir)]
    if image_loop:
        lines.extend(
            [
                "image_count=0",
                "while IFS= read -r image_id; do",
                "  image_count=$((image_count + 1))",
                f'  if [ "$image_count" -gt {MONITOR_MAX_IMAGES_PER_WORKDIR} ]; then',
                '    emit_monitor_frame parser_guard "$requested_workdir" '
                "remote_neb_image_limit_exceeded bash -c " + quote_linux("exit 45"),
                "    break",
                "  fi",
                '  requested_parent="$requested_workdir/$image_id"',
                '  resolved_parent="$resolved_workdir/$image_id"',
            ]
        )
    else:
        lines.extend(
            [
                'requested_parent="$requested_workdir"',
                'resolved_parent="$resolved_workdir"',
            ]
        )
    lines.extend(
        [
            f"  for file_spec in {spec_words}; do"
            if image_loop
            else f"for file_spec in {spec_words}; do",
            "    name=${file_spec%%:*}" if image_loop else "  name=${file_spec%%:*}",
            "    limit=${file_spec##*:}" if image_loop else "  limit=${file_spec##*:}",
            '    requested_file="$requested_parent/$name"'
            if image_loop
            else '  requested_file="$requested_parent/$name"',
            '    candidate_file="$resolved_parent/$name"'
            if image_loop
            else '  candidate_file="$resolved_parent/$name"',
            '    if [ -L "$candidate_file" ]; then'
            if image_loop
            else '  if [ -L "$candidate_file" ]; then',
            '      resolved_file=$(readlink -f -- "$candidate_file")'
            if image_loop
            else '    resolved_file=$(readlink -f -- "$candidate_file")',
            '      [ -n "$resolved_file" ] || resolved_file="$candidate_file"'
            if image_loop
            else '    [ -n "$resolved_file" ] || resolved_file="$candidate_file"',
            '      key="v1|$(hex_text "$requested_file")|$(hex_text "$resolved_file")|0|0"'
            if image_loop
            else '    key="v1|$(hex_text "$requested_file")|$(hex_text "$resolved_file")|0|0"',
            f'      emit_monitor_frame {source} "$key" remote_vasp_parser_file_symlink_rejected bash -c {quote_linux("exit 45")}'
            if image_loop
            else f'    emit_monitor_frame {source} "$key" remote_vasp_parser_file_symlink_rejected bash -c {quote_linux("exit 45")}',
            "      continue" if image_loop else "    continue",
            "    fi" if image_loop else "  fi",
            '    resolved_file=$(readlink -f -- "$candidate_file")'
            if image_loop
            else '  resolved_file=$(readlink -f -- "$candidate_file")',
            '    if [ ! -e "$candidate_file" ]; then'
            if image_loop
            else '  if [ ! -e "$candidate_file" ]; then',
            '      resolved_file="$candidate_file"'
            if image_loop
            else '    resolved_file="$candidate_file"',
            '      key="v1|$(hex_text "$requested_file")|$(hex_text "$resolved_file")|0|0"'
            if image_loop
            else '    key="v1|$(hex_text "$requested_file")|$(hex_text "$resolved_file")|0|0"',
            f'      emit_monitor_frame {source} "$key" remote_vasp_parser_file_read_failed bash -c {quote_linux("exit 44")}'
            if image_loop
            else f'    emit_monitor_frame {source} "$key" remote_vasp_parser_file_read_failed bash -c {quote_linux("exit 44")}',
            "      continue" if image_loop else "    continue",
            "    fi" if image_loop else "  fi",
            '    case "$resolved_file" in "$resolved_root"|"$resolved_root"/*) ;; *)'
            if image_loop
            else '  case "$resolved_file" in "$resolved_root"|"$resolved_root"/*) ;; *)',
            '      key="v1|$(hex_text "$requested_file")|$(hex_text "$resolved_file")|0|0"'
            if image_loop
            else '    key="v1|$(hex_text "$requested_file")|$(hex_text "$resolved_file")|0|0"',
            f'      emit_monitor_frame {source} "$key" remote_path_root_escape bash -c {quote_linux("exit 45")}'
            if image_loop
            else f'    emit_monitor_frame {source} "$key" remote_path_root_escape bash -c {quote_linux("exit 45")}',
            "      continue ;;" if image_loop else "    continue ;;",
            "    esac" if image_loop else "  esac",
            '    if [ ! -f "$resolved_file" ]; then'
            if image_loop
            else '  if [ ! -f "$resolved_file" ]; then',
            '      key="v1|$(hex_text "$requested_file")|$(hex_text "$resolved_file")|0|0"'
            if image_loop
            else '    key="v1|$(hex_text "$requested_file")|$(hex_text "$resolved_file")|0|0"',
            f'      emit_monitor_frame {source} "$key" remote_vasp_parser_file_read_failed bash -c {quote_linux("exit 44")}'
            if image_loop
            else f'    emit_monitor_frame {source} "$key" remote_vasp_parser_file_read_failed bash -c {quote_linux("exit 44")}',
            "      continue" if image_loop else "    continue",
            "    fi" if image_loop else "  fi",
            '    size=$(wc -c < "$resolved_file" | tr -d " ")'
            if image_loop
            else '  size=$(wc -c < "$resolved_file" | tr -d " ")',
            '    if [ "$size" -gt "$limit" ]; then truncated=1; else truncated=0; fi'
            if image_loop
            else '  if [ "$size" -gt "$limit" ]; then truncated=1; else truncated=0; fi',
            '    key="v1|$(hex_text "$requested_file")|$(hex_text "$resolved_file")|$size|$truncated"'
            if image_loop
            else '  key="v1|$(hex_text "$requested_file")|$(hex_text "$resolved_file")|$size|$truncated"',
            f'    emit_monitor_frame {source} "$key" remote_vasp_parser_file_read_failed bash -c {capture_command} _{capture_arguments}'
            if image_loop
            else f'  emit_monitor_frame {source} "$key" remote_vasp_parser_file_read_failed bash -c {capture_command} _{capture_arguments}',
            "  done" if image_loop else "done",
        ]
    )
    if image_loop:
        lines.extend(
            [
                "done < <(",
                "  find \"$resolved_workdir\" -mindepth 1 -maxdepth 1 -type d -printf '%f\\n' "
                "| awk '/^[0-9]+$/' | sort -V",
                ")",
            ]
        )
    return "\n".join(lines)


def _blocked_snapshot(*, target: str, observed_at: datetime, blockers: dict[str, str]) -> JsonDict:
    observations = tuple(
        TransportPathObservation(
            logical_name="vasp_workdir",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=workdir,
            resolved_path=None,
            missing_policy=TransportMissingPolicy.REPORT,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class=blocker,
                message="remote monitor request was rejected before transport",
                retryable=False,
            ),
        )
        for workdir, blocker in blockers.items()
    )
    receipt = project_transport_receipt(
        {"status": "BLOCK"},
        operation=TransportOperation.SNAPSHOT,
        execution_location=TransportExecutionLocation.REMOTE_TARGET,
        transport=TransportKind.SSH_COMMAND,
        target=target,
        client_workdir=str(PROJECT_ROOT),
        observations=observations,
        observed_at=observed_at,
        receipt_status=TransportReceiptStatus.BLOCKED,
        limitations=("rejected_before_transport",),
    )["transport_receipt"]
    return MonitorSnapshotReceipt(
        snapshot_id=f"monitor-snapshot:{observed_at.isoformat()}",
        observed_at=observed_at,
        target=target,
        status=MonitorSnapshotStatus.BLOCKED,
        transport_receipt=receipt,
    ).model_dump(mode="json")


def _ensure_frame_coverage(
    frames: list[JsonDict], *, job_ids: list[str], workdirs: list[str]
) -> list[JsonDict]:
    expected = {"queue", "nodes", "partitions"}
    expected.update(f"{source}:{job_id}" for job_id in job_ids for source in ("scontrol", "sacct"))
    expected.update(
        f"{source}:{workdir}" for workdir in workdirs for source in ("progress", "images")
    )
    present = {str(frame["source_id"]) for frame in frames}
    for source_id in sorted(expected - present):
        source, _, key = source_id.partition(":")
        frames.append(
            {
                "source": source,
                "key": key,
                "source_id": source_id,
                "status": "failed",
                "raw_started_at": None,
                "raw_completed_at": None,
                "failure_class": "monitor_source_missing",
                "payload": "",
            }
        )
    return frames


def _mark_observed_frames_failed(
    frames: list[JsonDict],
    *,
    failure_class: str,
    source: str | None = None,
    source_ids: set[str] | None = None,
) -> None:
    """Turn projection errors into source-local failures without losing other frames."""

    for frame in frames:
        if frame.get("status") != "observed":
            continue
        if source is not None and frame.get("source") != source:
            continue
        if source_ids is not None and str(frame.get("source_id")) not in source_ids:
            continue
        frame["status"] = "failed"
        frame["failure_class"] = failure_class
        frame["payload"] = ""


def _source_observation(frame: JsonDict) -> MonitorSourceObservation:
    status = MonitorSourceStatus(str(frame["status"]))
    error = (
        TransportObservationError(
            failure_class=str(frame["failure_class"]),
            message=f"{frame['source']} monitor observation failed",
            retryable=False,
        )
        if status == MonitorSourceStatus.FAILED
        else None
    )
    return MonitorSourceObservation(
        source_id=str(frame["source_id"]),
        kind=SOURCE_KINDS[str(frame["source"])],
        required=str(frame["source"]) not in {"log", "images", "parser_file", "image_file", "convergence"},
        status=status,
        raw_started_at=frame.get("raw_started_at"),
        raw_completed_at=frame.get("raw_completed_at"),
        clock_domain=MonitorClockDomain.REMOTE_HOST,
        comparable_to_observed_at=False,
        error=error,
    )


def _node_observations(
    cluster: Any, rows: list[JsonDict], topology: dict[str, list[str]]
) -> tuple[MonitorNodeObservation, ...]:
    nodes = cluster.dedupe_sinfo_nodes(rows)
    cluster.apply_partition_topology(nodes, topology)
    result = []
    for node in nodes:
        parts = [
            cluster.positive_int(value, default=-1)
            for value in str(node.get("cpu_state") or "").split("/")
        ]
        if len(parts) != 4 or any(value < 0 for value in parts):
            raise ValueError("monitor node CPU state is malformed")
        allocated, idle, other, total = parts
        result.append(
            MonitorNodeObservation(
                physical_node_id=str(node.get("node") or ""),
                state=str(node.get("state") or ""),
                partitions=tuple(node.get("partitions") or []),
                allocated_cpus=allocated,
                idle_cpus=idle,
                other_cpus=other,
                total_cpus=total,
                is_full_node_idle=cluster.node_is_full_node_eligible(node),
                eligibility_reason=str(node.get("eligible_reason") or "cpu_state_not_fully_free"),
                raw_cpu_state=str(node.get("cpu_state") or ""),
            )
        )
    return tuple(result)


def _job_observations(
    cluster: Any, frames: list[JsonDict], job_ids: list[str]
) -> MonitorJobObservations:
    lookup: dict[str, JsonDict | None] = {}
    accounting: dict[str, JsonDict | None] = {}
    errors: dict[str, TransportObservationError] = {}
    for job_id in job_ids:
        scontrol = next(
            (frame for frame in frames if frame["source_id"] == f"scontrol:{job_id}"), None
        )
        sacct = next((frame for frame in frames if frame["source_id"] == f"sacct:{job_id}"), None)
        primary = (
            cluster.enrich_job_detail_paths(cluster.parse_scontrol_jobs(scontrol["payload"]))
            if scontrol and scontrol["status"] == "observed"
            else []
        )
        account_rows = (
            cluster.parse_sacct_jobs(sacct["payload"])
            if sacct and sacct["status"] == "observed"
            else []
        )
        from quantum_job_status import allocation_job_id

        primary_matches = [row for row in primary if allocation_job_id(row) == job_id]
        account_matches = [row for row in account_rows if allocation_job_id(row) == job_id]
        duplicate = len(primary_matches) > 1 or len(account_matches) > 1
        account = account_matches[0] if len(account_matches) == 1 else None
        found = None if duplicate else (primary_matches[0] if primary_matches else account)
        lookup[job_id] = found
        accounting[job_id] = account
        if found is None:
            failure = (
                "scheduler_job_duplicate"
                if duplicate
                else next(
                    (
                        frame.get("failure_class")
                        for frame in (scontrol, sacct)
                        if frame and frame.get("failure_class")
                    ),
                    "scheduler_job_not_found",
                )
            )
            errors[job_id] = TransportObservationError(
                failure_class=str(failure),
                message="scheduler did not return the requested job",
                retryable=False,
            )
    return MonitorJobObservations(
        requested_job_ids=tuple(job_ids),
        lookup_by_job=lookup,
        errors_by_job=errors,
        accounting_by_job=accounting,
    )


def _truncate_utf8_tail(value: str, max_bytes: int) -> tuple[str, bool]:
    encoded = value.encode("utf-8")
    if len(encoded) <= max_bytes:
        return value, False
    if max_bytes <= 0:
        return "", bool(encoded)
    return encoded[-max_bytes:].decode("utf-8", errors="ignore"), True


def _json_size_bytes(value: object) -> int:
    return len(
        json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    )


def _bounded_progress_task(task: JsonDict, *, transport_capped: bool) -> JsonDict:
    bounded = dict(task)
    timing = bounded.pop("latest_outcar_loop", None)
    if timing and last_electronic_loop_seconds(timing[:256]) is not None:
        bounded["latest_outcar_loop"] = timing[:256]
    tails: dict[str, str] = {}
    for field in MONITOR_PROGRESS_TAIL_FIELDS:
        raw_tail = str(task.get(field) or "")
        tail, truncated = _truncate_utf8_tail(raw_tail, MONITOR_TAIL_MAX_BYTES)
        bounded[field] = tail
        bounded[f"{field}_truncated"] = truncated or (
            transport_capped and len(raw_tail.encode("utf-8")) >= MONITOR_TAIL_MAX_BYTES
        )
        tails[field] = tail
    if _json_size_bytes(bounded) <= MONITOR_PROGRESS_MAX_ITEM_BYTES:
        return bounded

    empty = dict(bounded)
    for field in MONITOR_PROGRESS_TAIL_FIELDS:
        empty[field] = ""
        empty[f"{field}_truncated"] = bool(tails[field]) or bool(bounded[f"{field}_truncated"])
    if _json_size_bytes(empty) > MONITOR_PROGRESS_MAX_ITEM_BYTES:
        raise ValueError("monitor progress metadata exceeds its byte limit")

    best = empty
    low = 0
    high = max((len(value.encode("utf-8")) for value in tails.values()), default=0)
    while low <= high:
        byte_limit = (low + high) // 2
        candidate = dict(bounded)
        for field, value in tails.items():
            tail, truncated = _truncate_utf8_tail(value, byte_limit)
            candidate[field] = tail
            candidate[f"{field}_truncated"] = truncated or bool(bounded[f"{field}_truncated"])
        if _json_size_bytes(candidate) <= MONITOR_PROGRESS_MAX_ITEM_BYTES:
            best = candidate
            low = byte_limit + 1
        else:
            high = byte_limit - 1
    return best


def _progress_observations(
    cluster: Any,
    frames: list[JsonDict],
    *,
    transport_capped: bool,
) -> tuple[JsonDict, ...]:
    tasks: list[JsonDict] = []
    for frame in frames:
        if frame["source"] == "progress" and frame["status"] == "observed":
            tasks.extend(
                cluster.ensure_vasp_progress_task_coverage(
                    [frame["key"]], cluster.parse_remote_vasp_progress(frame["payload"])
                )
            )
    return tuple(_bounded_progress_task(task, transport_capped=transport_capped) for task in tasks)


def _path(
    path: str,
    logical_name: str,
    *,
    resolved_path: str | None = None,
    size: int | None = None,
    status: TransportPathStatus = TransportPathStatus.OBSERVED,
    missing_policy: TransportMissingPolicy = TransportMissingPolicy.REPORT,
    failure_class: str | None = None,
) -> TransportPathObservation:
    return TransportPathObservation(
        logical_name=logical_name,
        path_domain=TransportPathDomain.REMOTE_POSIX,
        requested_path=path,
        resolved_path=(
            resolved_path or path
            if status == TransportPathStatus.OBSERVED
            else resolved_path
            if status == TransportPathStatus.FAILED
            else None
        ),
        missing_policy=missing_policy,
        status=status,
        exists=True
        if status == TransportPathStatus.OBSERVED
        else False
        if status == TransportPathStatus.MISSING
        else None,
        byte_size=size if status == TransportPathStatus.OBSERVED else None,
        error=TransportObservationError(
            failure_class=failure_class or "monitor_path_probe_failed",
            message="monitor path observation failed",
            retryable=False,
        )
        if status == TransportPathStatus.FAILED
        else None,
    )


def _progress_paths(tasks: tuple[JsonDict, ...]) -> list[TransportPathObservation]:
    observations: list[TransportPathObservation] = []
    for task in tasks:
        workdir = str(task.get("workdir") or "")
        path_status = TransportPathStatus(str(task.get("path_status") or "observed"))
        raw_task_error = task.get("error")
        task_error: JsonDict = raw_task_error if isinstance(raw_task_error, dict) else {}
        observations.append(
            _path(
                workdir,
                "vasp_workdir",
                resolved_path=optional_string(task.get("resolved_workdir")),
                status=path_status,
                missing_policy=TransportMissingPolicy.REQUIRED,
                failure_class=str(task_error.get("failure_class") or "progress_path_probe_failed"),
            )
        )
        for name, file_data in (task.get("files") or {}).items():
            file_status = TransportPathStatus(
                str(
                    file_data.get("path_status")
                    or ("observed" if file_data.get("exists") else "missing")
                )
            )
            file_error = file_data.get("error") if isinstance(file_data.get("error"), dict) else {}
            observations.append(
                _path(
                    str(file_data.get("requested_path") or posixpath.join(workdir, name)),
                    str(name),
                    resolved_path=optional_string(file_data.get("resolved_path")),
                    size=file_data.get("size"),
                    status=file_status,
                    failure_class=str(
                        file_error.get("failure_class") or "progress_file_probe_failed"
                    ),
                )
            )
    return observations


def _log_observations(
    frames: list[JsonDict], *, transport_capped: bool
) -> tuple[MonitorLogObservation, ...]:
    logs = []
    for frame in frames:
        if frame["source"] == "parser_file":
            logs.append(_parser_file_log_observation(frame))
            continue
        if frame["source"] != "log":
            continue
        status = TransportPathStatus(str(frame["status"]))
        path = str(frame["key"])
        raw_tail = str(frame["payload"]) if status == TransportPathStatus.OBSERVED else ""
        tail, truncated = _truncate_utf8_tail(raw_tail, MONITOR_TAIL_MAX_BYTES)
        logs.append(
            MonitorLogObservation(
                logical_name=posixpath.basename(path),
                source_ref=f"log:{path}",
                path_observation=_path(
                    path,
                    posixpath.basename(path),
                    size=len(tail.encode("utf-8")),
                    status=status,
                    failure_class=optional_string(frame.get("failure_class")),
                ),
                tail=tail,
                truncated=truncated
                or (transport_capped and len(raw_tail.encode("utf-8")) >= MONITOR_TAIL_MAX_BYTES),
            )
        )
    return tuple(logs)


def _parser_file_log_observation(frame: JsonDict) -> MonitorLogObservation:
    status = TransportPathStatus(str(frame["status"]))
    path = str(frame["key"])
    tail = str(frame["payload"]) if status == TransportPathStatus.OBSERVED else ""
    return MonitorLogObservation(
        logical_name=posixpath.basename(path),
        source_ref=f"{frame['source']}:{path}",
        path_observation=_path(
            path,
            posixpath.basename(path),
            resolved_path=optional_string(frame.get("resolved_path")),
            size=int(frame.get("full_size_bytes") or 0),
            status=status,
            failure_class=optional_string(frame.get("failure_class")),
        ),
        tail=tail,
        truncated=bool(frame.get("truncated", False)),
    )


def _image_observations(frames: list[JsonDict]) -> tuple[MonitorImageObservation, ...]:
    images: list[MonitorImageObservation] = []
    image_logs: dict[str, list[MonitorLogObservation]] = {}
    for frame in frames:
        if frame["source"] != "image_file":
            continue
        image_path = posixpath.dirname(str(frame["key"]))
        image_logs.setdefault(image_path, []).append(_parser_file_log_observation(frame))
    for frame in frames:
        if frame["source"] != "images" or frame["status"] != "observed":
            continue
        image_ids = [
            line.strip()
            for line in str(frame["payload"]).splitlines()
            if re.fullmatch(r"\d+", line.strip())
        ]
        for index, image_id in enumerate(image_ids):
            role = (
                "initial" if index == 0 else "final" if index == len(image_ids) - 1 else "internal"
            )
            image_path = posixpath.join(str(frame["key"]), image_id)
            images.append(
                MonitorImageObservation(
                    image_id=image_id,
                    role=role,
                    workdir_observation=_path(image_path, "image_workdir"),
                    logs=tuple(
                        sorted(
                            image_logs.get(image_path, []),
                            key=lambda item: item.logical_name,
                        )
                    ),
                )
            )
    return tuple(images)


def _classify_markers(
    logs: tuple[MonitorLogObservation, ...], progress: tuple[JsonDict, ...]
) -> tuple[tuple[MonitorWarningClass, ...], tuple[MonitorFatalMarker, ...]]:
    texts: dict[str, tuple[str, str]] = {}
    for log in logs:
        path = log.path_observation.requested_path
        if log.tail and path:
            texts.setdefault(path, (log.source_ref, log.tail))
    for task in progress:
        workdir = str(task.get("workdir") or "")
        for field, name in (
            ("outcar_tail", "OUTCAR"),
            ("oszicar_tail", "OSZICAR"),
            ("vasp_err_tail", "vasp.err"),
        ):
            if task.get(field):
                path = posixpath.join(workdir, name)
                texts.setdefault(path, (f"progress:{workdir}:{field}", str(task[field])))

    warning_hits: dict[str, list[tuple[str, str]]] = {
        warning_class: [] for warning_class, _pattern in MONITOR_WARNING_PATTERNS
    }
    fatal_hits: dict[str, list[tuple[str, str]]] = {
        marker: [] for marker, _pattern in MONITOR_FATAL_PATTERNS
    }
    for source_ref, text in texts.values():
        for line in text.splitlines():
            sample = line.strip()
            for warning_class, pattern in MONITOR_WARNING_PATTERNS:
                if pattern.search(line):
                    warning_hits[warning_class].append((source_ref, sample))
            matched_fatals: set[str] = set()
            for marker, pattern in MONITOR_FATAL_PATTERNS:
                if not pattern.search(line):
                    continue
                if marker == "vasp_error" and matched_fatals.intersection(
                    {"edddav_error", "eddrmm_error"}
                ):
                    continue
                fatal_hits[marker].append((source_ref, sample))
                matched_fatals.add(marker)

    warnings = tuple(
        MonitorWarningClass(
            warning_class=warning_class,
            count=len(hits),
            samples=tuple(dict.fromkeys(line for _ref, line in hits))[:3],
            source_refs=tuple(dict.fromkeys(ref for ref, _line in hits)),
        )
        for warning_class, hits in warning_hits.items()
        if hits
    )
    fatals = tuple(
        MonitorFatalMarker(
            marker=marker,
            count=len(hits),
            samples=tuple(dict.fromkeys(line for _ref, line in hits))[:3],
            source_refs=tuple(dict.fromkeys(ref for ref, _line in hits)),
        )
        for marker, hits in fatal_hits.items()
        if hits
    )
    return warnings, fatals


def _walltime_budget_warnings(
    jobs: MonitorJobObservations,
    progress: tuple[JsonDict, ...],
    *,
    minimum_electronic_loops: int,
) -> tuple[MonitorWarningClass, ...]:
    """Report a risk only when one job maps to one bounded OUTCAR observation."""

    warnings: list[MonitorWarningClass] = []
    for job_id, job in jobs.lookup_by_job.items():
        if not isinstance(job, dict):
            continue
        workdir = str(job.get("WorkDir") or "")
        if not workdir:
            continue
        observations = [
            item
            for item in progress
            if str(item.get("workdir") or "") == workdir
            and str(item.get("resolved_workdir") or "") == workdir
            and item.get("path_status") == "observed"
            and (item.get("latest_outcar_loop") or item.get("outcar_tail"))
        ]
        if len(observations) != 1:
            continue
        observation = observations[0]
        assessment = assess_walltime_budget(
            job,
            str(observation.get("latest_outcar_loop") or observation["outcar_tail"]),
            minimum_electronic_loops=minimum_electronic_loops,
        )
        if assessment.get("status") != "risk":
            continue
        sample = (
            f"[{WALLTIME_RULE_ID}@{WALLTIME_RULE_VERSION}] estimated minimum "
            "electronic-loop budget exceeds remaining Slurm walltime: "
            f"{assessment['required_seconds']:.1f}s required for "
            f"{assessment['minimum_electronic_loops']} loops, "
            f"{assessment['remaining_seconds']}s remain"
        )
        warnings.append(
            MonitorWarningClass(
                warning_class="WALLTIME_BUDGET_RISK",
                count=1,
                samples=(sample,),
                source_refs=(
                    f"scontrol:{job_id}",
                    f"progress:{workdir}:"
                    + (
                        "latest_outcar_loop"
                        if observation.get("latest_outcar_loop")
                        else "outcar_tail"
                    ),
                ),
            )
        )
    return tuple(warnings)


def _transport_status(status: object) -> TransportReceiptStatus:
    normalized = str(status or "").lower()
    if normalized in {"fixture", "completed", "ok"}:
        return TransportReceiptStatus.COMPLETED
    if normalized in {"partial", "partial_ok"}:
        return TransportReceiptStatus.PARTIAL
    if normalized in {"block", "blocked"}:
        return TransportReceiptStatus.BLOCKED
    return TransportReceiptStatus.FAILED


def _snapshot_status(
    receipt: TransportReceiptStatus,
    sources: tuple[MonitorSourceObservation, ...],
    paths: tuple[TransportPathObservation, ...],
) -> MonitorSnapshotStatus:
    if receipt == TransportReceiptStatus.BLOCKED:
        return MonitorSnapshotStatus.BLOCKED
    if receipt == TransportReceiptStatus.FAILED:
        return MonitorSnapshotStatus.FAILED
    if receipt == TransportReceiptStatus.PARTIAL:
        return MonitorSnapshotStatus.PARTIAL
    if any(
        source.error is not None
        and source.error.failure_class == MONITOR_PARSER_SCOPE_FAILURE_CLASS
        for source in sources
    ):
        return MonitorSnapshotStatus.PARTIAL
    if sources and not any(source.status == MonitorSourceStatus.OBSERVED for source in sources):
        if sources and all(
            source.status == MonitorSourceStatus.FAILED
            and source.error is not None
            and source.error.failure_class == "monitor_source_missing"
            for source in sources
        ):
            return MonitorSnapshotStatus.PARTIAL
        return MonitorSnapshotStatus.FAILED
    if any(
        source.status == MonitorSourceStatus.FAILED
        or (source.required and source.status != MonitorSourceStatus.OBSERVED)
        for source in sources
    ):
        return MonitorSnapshotStatus.PARTIAL
    if any(
        path.status == TransportPathStatus.FAILED
        or (
            path.missing_policy == TransportMissingPolicy.REQUIRED
            and path.status != TransportPathStatus.OBSERVED
        )
        for path in paths
    ):
        return MonitorSnapshotStatus.PARTIAL
    return MonitorSnapshotStatus.COMPLETED
