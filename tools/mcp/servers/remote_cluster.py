from __future__ import annotations

import posixpath
import re
from pathlib import Path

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
from chem_mcp_shared import (
    PROJECT_ROOT,
    REMOTE_DEFAULT_TARGET,
    REMOTE_PROJECT_ROOT,
    JsonDict,
    is_transient_ssh_disconnect,
    known_remote_targets,
    normalize_remote_target,
    optional_string,
    project_transport_receipt,
    quote_linux,
    quote_linux_args,
    remote_project_root_for_target,
    remote_read_path_blocker,
    run_remote_process,
    run_remote_snapshot_process,
)

from servers.remote_monitor_snapshot import (
    DEFAULT_MONITOR_LINES,
)
from servers.remote_monitor_snapshot import (
    parse_remote_vasp_monitor_frames as parse_remote_vasp_monitor_frames,
)
from servers.remote_monitor_snapshot import (
    remote_vasp_monitor_snapshot as remote_vasp_monitor_snapshot,
)

REMOTE_BACKENDS = {"local", "remote"}


def resolve_remote_backend(arguments: JsonDict) -> tuple[str | None, JsonDict | None]:
    if "backend" not in arguments:
        return "remote", None
    backend = arguments.get("backend")
    if isinstance(backend, str) and backend in REMOTE_BACKENDS:
        return backend, None
    return None, {
        "status": "BLOCK",
        "failure_class": "backend_invalid",
        "blockers": ["backend_must_be_local_or_remote"],
        "backend": backend if isinstance(backend, str) else None,
        "side_effects_executed": False,
        "can_promote_to_success": False,
    }


def remote_slurm_queue(arguments: JsonDict) -> JsonDict:
    project_filter = optional_string(arguments.get("project_filter"))
    engine = optional_string(arguments.get("engine"))
    job_name_prefix = optional_string(arguments.get("job_name_prefix"))
    workdir_prefix = optional_string(arguments.get("workdir_prefix"))
    user = optional_string(arguments.get("user"))
    if user and re.fullmatch(r"[A-Za-z0-9_.][A-Za-z0-9_.-]{0,63}", user) is None:
        return {
            "status": "BLOCK",
            "failure_class": "slurm_user_filter_invalid",
            "blockers": ["user_must_be_a_single_slurm_account_name"],
            "target": optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET,
            "filters": {"user": user},
            "jobs": [],
            "can_promote_to_success": False,
        }
    states = {str(state).upper() for state in arguments.get("states") or []}
    user_filter = f"-u {quote_linux(user)} " if user else ""
    command = f"squeue {user_filter}-h -o '%i|%P|%j|%u|%T|%M|%D|%R|%Z'"
    stdout, execution = remote_text_or_fixture(
        arguments,
        command,
        tool_id="squeue",
        side_effect_level="P3_remote_probe",
    )
    raw_lines = [line for line in stdout.splitlines() if line.strip()]
    jobs, parse_failures = parse_squeue_rows_with_diagnostics(stdout)
    raw_scheduler_stdout = arguments.get("scheduler_stdout")
    scheduler_jobs = (
        parse_squeue_rows(str(raw_scheduler_stdout))
        if raw_scheduler_stdout is not None
        else None
    )
    scheduler_match_count = arguments.get("scheduler_match_count")
    if scheduler_match_count is None and scheduler_jobs is not None:
        scheduler_match_count = len(scheduler_jobs)
    parsed_job_count = len(jobs)
    if user:
        jobs = [job for job in jobs if str(job.get("user")) == user]
    if engine:
        jobs = [job for job in jobs if queue_job_matches_engine(job, engine)]
    if job_name_prefix:
        jobs = [
            job
            for job in jobs
            if str(job.get("name", "")).lower().startswith(job_name_prefix.lower())
        ]
    if workdir_prefix:
        jobs = [
            job
            for job in jobs
            if str(job.get("workdir", "")).lower().startswith(workdir_prefix.lower())
        ]
    if project_filter:
        needle = project_filter.lower()
        jobs = [
            job
            for job in jobs
            if needle in str(job.get("name", "")).lower()
            or needle in str(job.get("workdir", "")).lower()
        ]
    if states:
        jobs = [job for job in jobs if str(job.get("state", "")).upper() in states]
    execution_ok = execution.get("status") in {"fixture", "completed"}
    if not execution_ok:
        status = classify_queue_transport_status(execution)
    elif scheduler_match_count is not None and int(scheduler_match_count) > 0 and not jobs:
        status = "scheduler_mismatch"
    elif raw_lines and parsed_job_count == 0:
        status = "parse_empty"
    elif parse_failures:
        # A partially parsed scheduler response is not a complete queue
        # observation. Preserve the valid rows, but force callers to handle
        # the malformed rows explicitly instead of treating the list as
        # authoritative.
        status = "parse_warning"
    elif not jobs:
        status = "no_jobs"
    else:
        status = "ok"
    return {
        "status": status,
        "target": optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET,
        "filters": {
            "project_filter": project_filter,
            "engine": engine,
            "job_name_prefix": job_name_prefix,
            "workdir_prefix": workdir_prefix,
            "user": user,
            "states": sorted(states),
        },
        "query": {
            "user": user,
            "target": optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET,
            "raw_match_count": len(raw_lines),
            "parsed_job_count": parsed_job_count,
            "filtered_job_count": len(jobs),
            "parse_failure_count": len(parse_failures),
            "scheduler_match_count": (
                int(scheduler_match_count) if scheduler_match_count is not None else None
            ),
        },
        "parse_failures": parse_failures,
        "jobs": jobs,
        "execution": execution,
        "boundary": "parsed Slurm queue snapshot only",
        "can_promote_to_success": False,
    }


def remote_node_status(arguments: JsonDict) -> JsonDict:
    requested_nodes = [str(node) for node in arguments.get("nodes") or []]
    dedupe = bool(arguments.get("dedupe"))
    full_node_only = bool(arguments.get("full_node_only"))
    command = "sinfo -h -N -o '%N|%t|%c|%C|%E'"
    stdout, execution = remote_text_or_fixture(
        arguments,
        command,
        tool_id="sinfo",
        side_effect_level="P3_remote_probe",
    )
    nodes, parse_failures = parse_sinfo_rows_with_diagnostics(stdout)
    raw_node_count = len(nodes)
    partition_topology = load_partition_topology(arguments)
    if requested_nodes:
        wanted = set(requested_nodes)
        nodes = [node for node in nodes if str(node.get("node")) in wanted]
    if dedupe:
        nodes = dedupe_sinfo_nodes(nodes)
    apply_partition_topology(nodes, partition_topology)
    if full_node_only:
        nodes = [node for node in nodes if node_is_full_node_eligible(node)]
    stderr = str(execution.get("stderr") or "").strip()
    raw_lines = [line for line in stdout.splitlines() if line.strip()]
    warnings = [
        line for line in raw_lines if line.lstrip().lower().startswith(("warning:", "sinfo:"))
    ]
    if execution.get("status") not in {"fixture", "completed"}:
        execution_status = (
            "command_error"
            if isinstance(execution.get("exit_code"), int) and execution["exit_code"] != 0
            else "transport_error"
        )
        status = classify_queue_transport_status(execution)
        stage = "execution"
    elif not raw_lines:
        execution_status = "completed"
        status = "parse_empty"
        stage = "parse"
    elif parse_failures and raw_node_count:
        execution_status = "completed"
        status = "parse_warning"
        stage = "parse"
    elif parse_failures:
        execution_status = "completed"
        status = "format_error"
        stage = "parse"
    elif warnings or stderr:
        execution_status = "completed"
        status = "warning"
        stage = "execution_warning"
    elif not nodes:
        execution_status = "completed"
        status = "no_nodes"
        stage = "filter"
    else:
        execution_status = "completed"
        status = "ok"
        stage = "complete"
    if not raw_lines:
        parse_status = "empty"
    elif parse_failures and not raw_node_count:
        parse_status = "invalid"
    elif parse_failures:
        parse_status = "partial"
    else:
        parse_status = "valid"
    return {
        "status": status,
        "stage": stage,
        "execution_status": execution_status,
        "parse_status": parse_status,
        "target": optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET,
        "nodes": nodes,
        "groups": group_nodes_by_cpu_count(nodes),
        "query": {
            "raw_line_count": len(raw_lines),
            "parsed_node_count": raw_node_count,
            "filtered_node_count": len(nodes),
            "parse_failure_count": len(parse_failures),
            "stderr_nonempty": bool(stderr),
        },
        "parse_failures": parse_failures,
        "warnings": warnings + ([stderr] if stderr else []),
        "execution": execution,
        "boundary": "parsed Slurm node snapshot only",
        "can_promote_to_success": False,
    }


def load_partition_topology(arguments: JsonDict) -> dict[str, list[str]]:
    if arguments.get("fixture_partition_stdout") is not None:
        return parse_partition_topology(str(arguments.get("fixture_partition_stdout") or ""))
    if arguments.get("fixture_stdout") is not None:
        return {}
    result = run_remote_process(
        target=normalize_remote_target(optional_string(arguments.get("target"))),
        remote_command="scontrol show partition -o",
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="scontrol-partitions",
        side_effect_level="P3_remote_probe",
    )
    if result.get("status") != "completed":
        return {}
    return parse_partition_topology(str(result.get("stdout") or ""))


def parse_partition_topology(stdout: str) -> dict[str, list[str]]:
    by_node: dict[str, list[str]] = {}
    for line in stdout.splitlines():
        partition_match = re.search(r"\bPartitionName=([^\s]+)", line)
        nodes_match = re.search(r"\bNodes=([^\s]+)", line)
        if not partition_match or not nodes_match:
            continue
        partition = partition_match.group(1)
        for chunk in split_slurm_nodelist(nodes_match.group(1)):
            for node in expand_sinfo_nodelist(chunk):
                by_node.setdefault(node, [])
                if partition not in by_node[node]:
                    by_node[node].append(partition)
    return by_node


def split_slurm_nodelist(value: str) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    bracket_depth = 0
    for char in value:
        if char == "[":
            bracket_depth += 1
        elif char == "]" and bracket_depth:
            bracket_depth -= 1
        if char == "," and bracket_depth == 0:
            chunk = "".join(current).strip()
            if chunk:
                chunks.append(chunk)
            current = []
            continue
        current.append(char)
    chunk = "".join(current).strip()
    if chunk:
        chunks.append(chunk)
    return chunks


def apply_partition_topology(nodes: list[JsonDict], topology: dict[str, list[str]]) -> None:
    if not topology:
        return
    for node in nodes:
        name = str(node.get("node") or "")
        partitions = topology.get(name)
        if partitions:
            node["partitions"] = partitions
            node["eligible_partitions"] = partitions


def remote_job_detail(arguments: JsonDict) -> JsonDict:
    job_ids = [str(job_id) for job_id in arguments.get("job_ids") or []]
    if not job_ids:
        raise ValueError("job_ids cannot be empty")
    executions: list[JsonDict] = []
    jobs: list[JsonDict] = []
    failed_by_job: dict[str, JsonDict] = {}
    fallback_used = False
    for job_id in job_ids:
        command = quote_linux_args(["scontrol", "show", "job", job_id, "-o"])
        stdout, execution = remote_text_or_fixture(
            arguments,
            command,
            tool_id="scontrol",
            side_effect_level="P3_remote_probe",
        )
        executions.append(execution)
        failed_by_job.setdefault(job_id, {})["primary"] = execution
        parsed_jobs = parse_scontrol_jobs(stdout)
        if execution.get("status") in {"fixture", "completed"} and parsed_jobs:
            jobs.extend(enrich_job_detail_paths(parsed_jobs))
            if not arguments.get("include_sacct"):
                continue
        if bool(arguments.get("include_sacct")):
            sacct_command = quote_linux_args(
                [
                    "sacct",
                    "-j",
                    job_id,
                    "--format=JobID,JobName,State,ExitCode,NodeList,WorkDir,AllocCPUS,AllocTRES,ElapsedRaw,NTasks,TotalCPU,MaxRSS",
                    "--units=M",
                    "-P",
                ]
            )
            sacct_stdout, sacct_execution = remote_text_or_fixture(
                arguments,
                sacct_command,
                tool_id="sacct",
                side_effect_level="P3_remote_probe",
            )
            executions.append(sacct_execution)
            failed_by_job.setdefault(job_id, {})["fallback"] = sacct_execution
            sacct_jobs = parse_sacct_jobs(sacct_stdout)
            if sacct_jobs:
                if execution.get("status") in {"fixture", "completed"} and parsed_jobs:
                    for job in jobs:
                        if job.get("JobId") == job_id:
                            job["accounting"] = next(
                                (row for row in sacct_jobs if row["JobId"] == job_id), None
                            )
                else:
                    fallback_used = True
                    jobs.extend(enrich_job_detail_paths(sacct_jobs))
    ok = all(execution.get("status") in {"fixture", "completed"} for execution in executions)
    found_job_ids = sorted({str(job.get("JobId") or job.get("JobID")) for job in jobs})
    missing_job_ids = [job_id for job_id in job_ids if job_id not in set(found_job_ids)]
    all_requested_found = not missing_job_ids
    if ok and all_requested_found and not fallback_used:
        status = "ok"
    elif jobs or missing_job_ids:
        status = "partial_ok"
    else:
        status = "failed"
    return {
        "status": status,
        "target": normalize_remote_target(optional_string(arguments.get("target"))),
        "job_ids": job_ids,
        "found_job_ids": found_job_ids,
        "missing_job_ids": missing_job_ids,
        "failed_by_job": failed_by_job,
        "jobs": jobs,
        "execution": merge_job_detail_executions(executions, status_override=status),
        "boundary": "parsed scheduler job detail snapshot only",
        "can_promote_to_success": False,
    }


def remote_project_tree(arguments: JsonDict) -> JsonDict:
    backend, blocker = resolve_remote_backend(arguments)
    if blocker:
        return blocker
    assert backend is not None
    project_root = str(arguments["project_root"])
    max_depth = int(arguments.get("max_depth") or 3)
    max_entries = int(arguments.get("max_entries") or 300)
    if backend == "local":
        entries = local_project_tree(
            Path(project_root), max_depth=max_depth, max_entries=max_entries
        )
        return {
            "status": "ok",
            "backend": backend,
            "project_root": str(Path(project_root).resolve()),
            "entries": entries,
            "truncated": len(entries) >= max_entries,
            "boundary": "bounded project tree snapshot only",
            "can_promote_to_success": False,
        }
    find_script = (
        f"find {quote_linux(project_root)} -maxdepth {max_depth} "
        f"-printf '%y|%s|%p\\n' 2>/dev/null | head -n {max_entries}"
    )
    stdout, execution = remote_text_or_fixture(
        arguments,
        "bash -lc " + quote_linux(find_script),
        tool_id="find",
        side_effect_level="P3_remote_read",
    )
    entries = parse_find_rows(stdout, project_root)
    return {
        "status": "ok" if execution.get("status") in {"fixture", "completed"} else "failed",
        "backend": backend,
        "target": optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET,
        "project_root": project_root,
        "entries": entries,
        "truncated": len(entries) >= max_entries,
        "execution": execution,
        "boundary": "bounded remote project tree snapshot only",
        "can_promote_to_success": False,
    }


def remote_vasp_progress(arguments: JsonDict) -> JsonDict:
    backend, blocker = resolve_remote_backend(arguments)
    if blocker:
        return blocker
    assert backend is not None
    workdirs = [str(path) for path in arguments.get("workdirs") or []]
    lines = int(arguments.get("lines") or DEFAULT_MONITOR_LINES)
    if not workdirs:
        raise ValueError("workdirs cannot be empty")
    if backend == "local":
        return {
            "status": "ok",
            "backend": backend,
            "tasks": [local_vasp_progress(Path(workdir), lines=lines) for workdir in workdirs],
            "boundary": "bounded VASP progress snapshot only",
            "can_promote_to_success": False,
        }
    target, target_blocker = resolve_remote_observation_target(arguments)
    if target_blocker is not None:
        tasks = [
            project_vasp_progress_task(
                {
                    "status": "failed",
                    "workdir": workdir,
                    "resolved_workdir": None,
                    "path_status": "failed",
                    "files": {},
                    "outcar_tail": "",
                    "oszicar_tail": "",
                    "vasp_err_tail": "",
                    "error": {
                        "failure_class": target_blocker,
                        "message": "remote VASP progress request has no usable target",
                    },
                },
                execution_location=TransportExecutionLocation.REMOTE_TARGET,
                transport=TransportKind.SSH_COMMAND,
                target=None,
                client_workdir=str(PROJECT_ROOT),
                path_domain=TransportPathDomain.REMOTE_POSIX,
            )
            for workdir in workdirs
        ]
        return {
            "status": "BLOCK",
            "backend": backend,
            "target": None,
            "tasks": tasks,
            "blockers": [target_blocker],
            "boundary": "bounded VASP progress snapshot only",
            "can_promote_to_success": False,
        }
    explicit_root = optional_string(arguments.get("remote_root"))
    configured_root, root_error = remote_project_root_for_target(
        target, fallback_root=REMOTE_PROJECT_ROOT
    )
    remote_root = explicit_root or configured_root or ""
    if explicit_root:
        root_error = None
    blocked_workdirs = (
        {
            workdir: blocker
            for workdir in workdirs
            if (
                blocker := root_error
                or remote_read_path_blocker(workdir, remote_root=remote_root)
            )
            is not None
        }
        if arguments.get("fixture_stdout") is None
        else {}
    )
    if blocked_workdirs:
        tasks = []
        for workdir in workdirs:
            blocker = blocked_workdirs.get(workdir)
            task: JsonDict = {
                "status": "failed",
                "workdir": workdir,
                "resolved_workdir": None,
                "path_status": "failed",
                "files": {},
                "outcar_tail": "",
                "oszicar_tail": "",
                "vasp_err_tail": "",
                "error": {
                    "failure_class": blocker or "remote_progress_not_executed",
                    "message": "remote progress request was rejected before transport",
                },
            }
            tasks.append(
                project_vasp_progress_task(
                    task,
                    execution_location=TransportExecutionLocation.REMOTE_TARGET,
                    transport=TransportKind.SSH_COMMAND,
                    target=target,
                    client_workdir=str(PROJECT_ROOT),
                    path_domain=TransportPathDomain.REMOTE_POSIX,
                )
            )
        return {
            "status": "BLOCK",
            "backend": backend,
            "target": target,
            "tasks": tasks,
            "blockers_by_workdir": blocked_workdirs,
            "boundary": "bounded VASP progress snapshot only",
            "can_promote_to_success": False,
        }
    remote_script = build_remote_vasp_progress_script(
        workdirs,
        lines,
        remote_root=remote_root,
    )
    stdout, execution = remote_text_or_fixture(
        arguments,
        "bash -lc " + quote_linux(remote_script),
        tool_id="remote-vasp-progress",
        side_effect_level="P3_remote_read",
        preserve_stdout=True,
    )
    parsed_tasks = ensure_vasp_progress_task_coverage(workdirs, parse_remote_vasp_progress(stdout))
    is_fixture = execution.get("status") == "fixture"
    execution_location = (
        TransportExecutionLocation.FIXTURE
        if is_fixture
        else TransportExecutionLocation.REMOTE_TARGET
    )
    transport = TransportKind.FIXTURE if is_fixture else TransportKind.SSH_COMMAND
    tasks = [
        project_vasp_progress_task(
            task,
            execution_location=execution_location,
            transport=transport,
            target=target,
            client_workdir=str(execution.get("client_workdir") or PROJECT_ROOT),
            path_domain=TransportPathDomain.REMOTE_POSIX,
            limitations=("fixture_requested_path_assumed_resolved",)
            if is_fixture and task.get("path_source") == "legacy_fixture"
            else (),
        )
        for task in parsed_tasks
    ]
    execution_ok = execution.get("status") in {"fixture", "completed"}
    task_rows_missing = any(task.get("status") == "failed" for task in tasks)
    scope_ambiguous = any(
        isinstance(task.get("error"), dict)
        and task["error"].get("failure_class") == "progress_scope_ambiguous"
        for task in tasks
    )
    progress_status = (
        "failed"
        if not execution_ok
        else "progress_scope_ambiguous"
        if scope_ambiguous
        else "parse_empty"
        if task_rows_missing
        else "ok"
    )
    return {
        "status": progress_status,
        "backend": backend,
        "target": target,
        "tasks": tasks,
        "execution": execution,
        "boundary": "bounded VASP progress snapshot only",
        "can_promote_to_success": False,
    }


def remote_text_or_fixture(
    arguments: JsonDict,
    remote_command: str,
    *,
    tool_id: str,
    side_effect_level: str,
    preserve_stdout: bool = False,
) -> tuple[str, JsonDict]:
    fixture_stdout = arguments.get("fixture_stdout")
    if fixture_stdout is not None:
        return str(fixture_stdout), {
            "status": "fixture",
            "tool_id": tool_id,
            "command_preview": remote_command,
        }
    runner = run_remote_snapshot_process if preserve_stdout else run_remote_process
    call = dict(
        target=normalize_remote_target(optional_string(arguments.get("target"))),
        remote_command=remote_command,
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=tool_id,
        side_effect_level=side_effect_level,
    )
    result = runner(**call)
    retry = tool_id in {"sinfo", "squeue"} and is_transient_ssh_disconnect(result)
    if retry:
        result = runner(**call)
    receipt = compact_process_result(result)
    if retry:
        receipt["retried_after_ssh_disconnect"] = True
    return str(result.get("stdout") or ""), receipt


def resolve_remote_observation_target(
    arguments: JsonDict,
) -> tuple[str | None, str | None]:
    """Resolve a target without leaking target configuration errors from read tools.

    Fixture observations are local and therefore do not need a configured SSH
    alias. Real remote observations return a stable blocker instead of raising
    ``ValueError`` before the transport layer can report its own status.
    """
    requested = optional_string(arguments.get("target"))
    if arguments.get("fixture_stdout") is not None and not requested and not REMOTE_DEFAULT_TARGET:
        return "fixture", None
    try:
        return normalize_remote_target(requested), None
    except ValueError as exc:
        message = str(exc)
        if message.startswith("remote_target_not_configured"):
            return None, "remote_target_not_configured"
        return None, "remote_target_invalid"


def remote_targets(_arguments: JsonDict) -> JsonDict:
    targets, target_aliases, ssh_config_aliases = known_remote_targets()
    return {
        "status": "ok" if targets else "needs_configuration",
        "default_target": REMOTE_DEFAULT_TARGET or None,
        "targets": targets,
        "target_aliases": target_aliases,
        "ssh_config_aliases": ssh_config_aliases,
        "required_configuration": []
        if targets
        else ["Set CHEM_REMOTE_SSH_TARGET or pass a target listed in ~/.ssh/config"],
        "boundary": "developer SSH target discovery only",
        "can_promote_to_success": False,
    }


def merge_job_detail_executions(
    executions: list[JsonDict], *, status_override: str | None = None
) -> JsonDict:
    return {
        "status": status_override
        or (
            "completed"
            if all(execution.get("status") in {"fixture", "completed"} for execution in executions)
            else "failed"
        ),
        "commands": [execution.get("command_preview") for execution in executions],
        "results": executions,
    }


def compact_process_result(result: JsonDict) -> JsonDict:
    return {
        "status": result.get("status"),
        "failure_class": result.get("failure_class"),
        "exit_code": result.get("exit_code"),
        "tool_id": result.get("tool_id"),
        "env_id": result.get("env_id"),
        "command_preview": result.get("command_preview"),
        "stderr": result.get("stderr"),
        "duration_seconds": result.get("duration_seconds"),
    }


def classify_queue_transport_status(execution: JsonDict) -> str:
    """Map SSH failures to a user-actionable queue status."""
    failure_class = str(execution.get("failure_class") or "")
    stderr = str(execution.get("stderr") or "").lower()
    if failure_class == "timeout" or any(
        marker in stderr
        for marker in (
            "connection timed out",
            "connection closed",
            "could not resolve hostname",
            "no route to host",
            "network is unreachable",
            "connection refused",
        )
    ):
        return "remote_unreachable"
    if any(marker in stderr for marker in ("permission denied", "access denied")):
        return "permission_denied"
    return "failed"


def parse_squeue_rows(stdout: str) -> list[JsonDict]:
    jobs, _parse_failures = parse_squeue_rows_with_diagnostics(stdout)
    return jobs


def parse_squeue_rows_with_diagnostics(stdout: str) -> tuple[list[JsonDict], list[str]]:
    jobs: list[JsonDict] = []
    parse_failures: list[str] = []
    keys = ["job_id", "partition", "name", "user", "state", "time", "nodes", "reason", "workdir"]
    for line in stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("|")
        if len(parts) < len(keys):
            parse_failures.append(line)
            continue
        row = {key: parts[index].strip() for index, key in enumerate(keys)}
        jobs.append(row)
    return jobs, parse_failures


def queue_job_matches_engine(job: JsonDict, engine: str) -> bool:
    normalized = engine.strip().lower().replace("-", "_")
    haystack = " ".join(str(job.get(key, "")) for key in ["name", "partition", "workdir"]).lower()
    if normalized in {"gaussian", "g16", "gauss"}:
        return any(token in haystack for token in ["gaussian", "g16", ".gjf", ".com"])
    if normalized == "vasp":
        return any(token in haystack for token in ["vasp", "potcar", "incar"])
    return normalized in haystack


def parse_sinfo_rows(stdout: str) -> list[JsonDict]:
    rows, _failures = parse_sinfo_rows_with_diagnostics(stdout)
    return rows


def parse_sinfo_rows_with_diagnostics(stdout: str) -> tuple[list[JsonDict], list[str]]:
    nodes: list[JsonDict] = []
    failures: list[str] = []
    keys = ["node", "state", "cpus", "cpu_state", "reason"]
    for line in stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("|")
        if line.lstrip().lower().startswith(("warning:", "sinfo:")):
            continue
        if len(parts) != len(keys) or not parts[0].strip() or not parts[1].strip():
            failures.append(line)
            continue
        node_names = expand_sinfo_nodelist(parts[0].strip())
        if not node_names:
            failures.append(line)
            continue
        row = {
            key: parts[index].strip() if index < len(parts) else ""
            for index, key in enumerate(keys)
        }
        for node_name in node_names:
            expanded = dict(row)
            expanded["node"] = node_name
            nodes.append(expanded)
    return nodes, failures


def dedupe_sinfo_nodes(nodes: list[JsonDict]) -> list[JsonDict]:
    merged: dict[str, JsonDict] = {}
    order: list[str] = []
    for node in nodes:
        name = str(node.get("node") or "")
        if not name:
            continue
        partition = str(node.get("reason") or "")
        if name not in merged:
            merged[name] = dict(node)
            merged[name]["partitions"] = [partition] if partition else []
            order.append(name)
            continue
        current = merged[name]
        if partition and partition not in current.setdefault("partitions", []):
            current["partitions"].append(partition)
        if "idle" in str(node.get("state") or "").lower():
            current["state"] = node.get("state")
            current["cpu_state"] = node.get("cpu_state")
        if positive_int(node.get("cpus"), default=0) > positive_int(current.get("cpus"), default=0):
            current["cpus"] = node.get("cpus")
        if not current.get("reason") and node.get("reason"):
            current["reason"] = node.get("reason")
    for name in order:
        eligible, reason = node_full_node_eligibility(merged[name])
        node_class = positive_int(merged[name].get("cpus"), default=0)
        merged[name]["node_class"] = node_class if node_class else None
        merged[name]["eligible_partitions"] = eligible_partitions_for_node(merged[name])
        merged[name]["eligible_for_full_node_submit"] = eligible
        merged[name]["eligible_reason"] = reason
        if not eligible:
            merged[name]["why_not_eligible"] = reason
    return [merged[name] for name in order]


def eligible_partitions_for_node(node: JsonDict) -> list[str]:
    partitions = [
        str(partition)
        for partition in node.get("partitions") or []
        if str(partition).strip() and str(partition).strip().lower() not in {"none", "(null)"}
    ]
    if partitions:
        return partitions
    cpus = positive_int(node.get("cpus"), default=0)
    if cpus == 104:
        return ["104cores"]
    if cpus == 64:
        return ["64cores"]
    if cpus == 52:
        return ["52cores1", "52cores2"]
    if cpus == 48:
        return ["48cores"]
    return []


def node_is_full_node_eligible(node: JsonDict) -> bool:
    eligible, _reason = node_full_node_eligibility(node)
    return eligible


def node_full_node_eligibility(node: JsonDict) -> tuple[bool, str]:
    state = str(node.get("state") or "").strip().lower()
    if state != "idle":
        return False, "node_not_idle"
    cpu_state = str(node.get("cpu_state") or "")
    cpus = positive_int(node.get("cpus"), default=0)
    if cpus <= 0:
        return False, "cpu_count_missing"
    parts = [positive_int(part, default=-1) for part in cpu_state.split("/")]
    if len(parts) == 4:
        allocated, idle, other, total = parts[:4]
        if allocated == 0 and idle == total == cpus and other == 0:
            return True, "idle_all_cpus_free"
        return False, "cpu_state_not_fully_free"
    return False, "cpu_state_not_fully_free"


def expand_sinfo_nodelist(raw: str) -> list[str]:
    value = raw.strip()
    if not value:
        return []
    match = re.fullmatch(r"([A-Za-z_-]*?)(\[(.+)\])", value)
    if not match:
        return [value]
    prefix = match.group(1)
    body = match.group(3)
    expanded: list[str] = []
    for chunk in body.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        range_match = re.fullmatch(r"(\d+)-(\d+)", chunk)
        if range_match:
            start = int(range_match.group(1))
            end = int(range_match.group(2))
            width = (
                max(len(range_match.group(1)), len(range_match.group(2)))
                if range_match.group(1).startswith("0") or range_match.group(2).startswith("0")
                else 0
            )
            expanded.extend([f"{prefix}{index:0{width}d}" for index in range(start, end + 1)])
            continue
        expanded.append(f"{prefix}{chunk}")
    return expanded or [value]


def group_nodes_by_cpu_count(nodes: list[JsonDict]) -> JsonDict:
    groups: dict[str, list[JsonDict]] = {}
    for node in nodes:
        cpus = str(node.get("cpus") or "")
        if cpus:
            groups.setdefault(cpus, []).append(node)
    return groups


def parse_scontrol_jobs(stdout: str) -> list[JsonDict]:
    logical_lines: list[str] = []
    current: list[str] = []
    for line in stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if "JobId=" in stripped and current:
            logical_lines.append(" ".join(current))
            current = [stripped]
        else:
            current.append(stripped)
    if current:
        logical_lines.append(" ".join(current))
    jobs: list[JsonDict] = []
    for line in logical_lines:
        fields = dict(re.findall(r"([A-Za-z][A-Za-z0-9_]+)=([^=\s]+)", line))
        if fields:
            jobs.append(fields)
    return jobs


def parse_sacct_jobs(stdout: str) -> list[JsonDict]:
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not lines:
        return []
    header = [part.strip() for part in lines[0].split("|")]
    data_lines = lines[1:] if any(name.lower() == "jobid" for name in header) else lines
    if not any(name.lower() == "jobid" for name in header):
        header = ["JobID", "JobName", "State", "ExitCode", "NodeList", "WorkDir"]
    jobs: list[JsonDict] = []
    steps: dict[str, list[JsonDict]] = {}
    for line in data_lines:
        parts = line.split("|")
        if len(parts) < 2:
            continue
        raw = {
            header[index]: parts[index].strip() if index < len(parts) else ""
            for index in range(len(header))
        }
        job_id = raw.get("JobID") or raw.get("JobId") or ""
        if "." in job_id:
            allocation = job_id.split(".", 1)[0]
            steps.setdefault(allocation, []).append({
                **raw, "JobId": job_id, "allocation_job_id": allocation,
                "record_scope": "step", "detail_source": "sacct",
            })
            continue
        jobs.append(
            {
                "JobId": job_id,
                "JobName": raw.get("JobName", ""),
                "JobState": raw.get("State", ""),
                "ExitCode": raw.get("ExitCode", ""),
                "NodeList": raw.get("NodeList", ""),
                "WorkDir": raw.get("WorkDir", ""),
                "SubmitLine": raw.get("SubmitLine", ""),
                "detail_source": "sacct",
                **({"StartTime": raw["Start"]} if "Start" in raw else {}),
                **({"SubmitTime": raw["Submit"]} if "Submit" in raw else {}),
                **{
                    key: raw[key] for key in (
                        "AllocCPUS", "AllocTRES", "ElapsedRaw", "NTasks", "TotalCPU", "MaxRSS"
                    ) if key in raw
                },
            }
        )
    for job in jobs:
        if job["JobId"] in steps:
            job["steps"] = steps[job["JobId"]]
    return jobs


def enrich_job_detail_paths(jobs: list[JsonDict]) -> list[JsonDict]:
    enriched = []
    for job in jobs:
        item = dict(job)
        if item.get("JobID") and not item.get("JobId"):
            item["JobId"] = item["JobID"]
        if item.get("StdOut"):
            item["stdout_path"] = item["StdOut"]
        if item.get("StdErr"):
            item["stderr_path"] = item["StdErr"]
        classify_submission_wrapper_failure(item)
        enriched.append(item)
    return enriched


def classify_submission_wrapper_failure(job: JsonDict) -> None:
    command = str(job.get("Command") or "")
    command_workdir = remote_command_workdir(command)
    if not command_workdir:
        return
    actual_workdir = str(job.get("WorkDir") or "")
    expected_workdir = command_workdir
    if normalize_remote_path(command_workdir) == (
        normalize_remote_path(actual_workdir) + "/submit"
    ):
        expected_workdir = actual_workdir
    blockers: list[str] = []
    if normalize_remote_path(actual_workdir) != normalize_remote_path(expected_workdir):
        blockers.append("slurm_workdir_mismatch")
    stdio_paths = [str(job.get(key) or "") for key in ["StdOut", "StdErr"]]
    stdio_paths = [path for path in stdio_paths if path]
    if stdio_paths and any(not remote_path_under(path, expected_workdir) for path in stdio_paths):
        blockers.append("slurm_stdio_outside_command_workdir")
    if not blockers:
        return
    job["failure_class"] = "submission_wrapper_failure"
    job["blockers"] = sorted({str(item) for item in [*job.get("blockers", []), *blockers]})
    job["expected_workdir_from_command"] = expected_workdir
    job["can_promote_to_success"] = False


def remote_command_workdir(command: str) -> str | None:
    text = command.strip().rstrip("/")
    if "/" not in text:
        return None
    lowered = text.lower()
    if not lowered.endswith((".sh", ".sbatch", ".slurm")):
        return None
    parent = text.rsplit("/", 1)[0]
    return parent or "/"


def normalize_remote_path(path: str) -> str:
    return path.strip().rstrip("/")


def remote_path_under(path: str, parent: str) -> bool:
    normalized_path = normalize_remote_path(path)
    normalized_parent = normalize_remote_path(parent)
    return normalized_path == normalized_parent or normalized_path.startswith(
        normalized_parent + "/"
    )


def positive_int(value: object, *, default: int = 0) -> int:
    try:
        text = str(value).strip()
        match = re.match(r"(\d+)", text)
        return int(match.group(1)) if match else default
    except (TypeError, ValueError):
        return default


def local_project_tree(root: Path, *, max_depth: int, max_entries: int) -> list[JsonDict]:
    root = root.resolve()
    if not root.exists():
        return []
    entries: list[JsonDict] = []
    for path in sorted([root, *root.rglob("*")]):
        relative = path.relative_to(root)
        depth = 0 if str(relative) == "." else len(relative.parts)
        if depth > max_depth:
            continue
        entries.append(project_tree_entry(path, root))
        if len(entries) >= max_entries:
            break
    return entries


def project_tree_entry(path: Path, root: Path) -> JsonDict:
    relative = path.relative_to(root)
    return {
        "path": str(path),
        "relative_path": "." if str(relative) == "." else str(relative).replace("\\", "/"),
        "type": "dir" if path.is_dir() else "file",
        "size": path.stat().st_size if path.is_file() else None,
    }


def parse_find_rows(stdout: str, root: str) -> list[JsonDict]:
    entries: list[JsonDict] = []
    root_text = root.rstrip("/")
    for line in stdout.splitlines():
        parts = line.split("|", 2)
        if len(parts) != 3:
            continue
        raw_type, raw_size, path = parts
        relative = "." if path == root_text else path.removeprefix(root_text + "/")
        entries.append(
            {
                "path": path,
                "relative_path": relative,
                "type": "dir" if raw_type == "d" else "file" if raw_type == "f" else raw_type,
                "size": int(raw_size) if raw_size.isdigit() else None,
            }
        )
    return entries


VASP_PROGRESS_FILENAMES = ("OUTCAR", "OSZICAR", "vasp.err", "CONTCAR", "vasprun.xml")
VASP_PROGRESS_TAIL_MAX_BYTES = 64 * 1024


def project_vasp_progress_task(
    task: JsonDict,
    *,
    execution_location: TransportExecutionLocation,
    transport: TransportKind,
    target: str | None,
    client_workdir: str,
    path_domain: TransportPathDomain,
    limitations: tuple[str, ...] = (),
) -> JsonDict:
    requested_workdir = str(task.get("workdir") or "")
    resolved_workdir = optional_string(task.get("resolved_workdir"))
    raw_path_status = str(task.get("path_status") or "").lower()
    raw_task_error = task.get("error")
    task_error: JsonDict = raw_task_error if isinstance(raw_task_error, dict) else {}
    if not raw_path_status:
        raw_path_status = (
            "failed"
            if task_error.get("failure_class") == "remote_progress_missing_row"
            else "missing"
            if task.get("status") == "missing"
            else "observed"
        )
    path_status = TransportPathStatus(raw_path_status)
    observation_error = (
        TransportObservationError(
            failure_class=str(task_error.get("failure_class") or "progress_path_probe_failed"),
            message="VASP progress workdir observation failed",
            retryable=False,
        )
        if path_status == TransportPathStatus.FAILED
        else None
    )
    workdir_observation = TransportPathObservation(
        logical_name="vasp_workdir",
        path_domain=path_domain,
        requested_path=requested_workdir,
        resolved_path=resolved_workdir if path_status == TransportPathStatus.OBSERVED else None,
        missing_policy=TransportMissingPolicy.REPORT,
        status=path_status,
        exists=True
        if path_status == TransportPathStatus.OBSERVED
        else False
        if path_status == TransportPathStatus.MISSING
        else None,
        error=observation_error,
    )
    observations = [workdir_observation]
    raw_files = task.get("files")
    files: JsonDict = raw_files if isinstance(raw_files, dict) else {}
    for name, raw_file in files.items():
        if not isinstance(raw_file, dict):
            continue
        file_status = TransportPathStatus(
            str(
                raw_file.get("path_status") or ("observed" if raw_file.get("exists") else "missing")
            )
        )
        requested_path = str(
            raw_file.get("requested_path")
            or (
                posixpath.join(requested_workdir, str(name))
                if path_domain == TransportPathDomain.REMOTE_POSIX
                else Path(requested_workdir) / str(name)
            )
        )
        resolved_path = optional_string(raw_file.get("resolved_path"))
        raw_error_value = raw_file.get("error")
        raw_error: JsonDict = raw_error_value if isinstance(raw_error_value, dict) else {}
        file_error = (
            TransportObservationError(
                failure_class=str(raw_error.get("failure_class") or "progress_file_probe_failed"),
                message="VASP progress file observation failed",
                retryable=False,
            )
            if file_status == TransportPathStatus.FAILED
            else None
        )
        file_observation = TransportPathObservation(
            logical_name=str(name),
            path_domain=path_domain,
            requested_path=requested_path,
            resolved_path=resolved_path if file_status == TransportPathStatus.OBSERVED else None,
            missing_policy=TransportMissingPolicy.REPORT,
            status=file_status,
            exists=True
            if file_status == TransportPathStatus.OBSERVED
            else False
            if file_status == TransportPathStatus.MISSING
            else None,
            byte_size=raw_file.get("size") if file_status == TransportPathStatus.OBSERVED else None,
            error=file_error,
        )
        raw_file["requested_path"] = requested_path
        raw_file["resolved_path"] = file_observation.resolved_path
        raw_file["missing_policy"] = TransportMissingPolicy.REPORT.value
        raw_file["path_status"] = file_status.value
        file_projection = project_transport_receipt(
            {"status": "failed" if file_status == TransportPathStatus.FAILED else "completed"},
            operation=TransportOperation.FILE_PROBE,
            execution_location=execution_location,
            transport=transport,
            target=target,
            client_workdir=client_workdir,
            observations=(file_observation,),
            receipt_status=TransportReceiptStatus.FAILED
            if file_status == TransportPathStatus.FAILED
            else TransportReceiptStatus.COMPLETED,
            limitations=limitations,
        )
        for key in ("execution_location", "transport", "target", "client_workdir"):
            raw_file[key] = file_projection[key]
        raw_file["transport_receipt"] = file_projection["transport_receipt"]
        observations.append(file_observation)
    task["resolved_workdir"] = workdir_observation.resolved_path
    task["path_status"] = path_status.value
    return project_transport_receipt(
        task,
        operation=TransportOperation.FILE_PROBE,
        execution_location=execution_location,
        transport=transport,
        target=target,
        client_workdir=client_workdir,
        observations=tuple(observations),
        receipt_status=TransportReceiptStatus.FAILED
        if path_status == TransportPathStatus.FAILED
        else TransportReceiptStatus.COMPLETED,
        limitations=limitations,
    )


def local_vasp_progress(workdir: Path, *, lines: int) -> JsonDict:
    requested_workdir = str(workdir)
    resolved_workdir = workdir.resolve()
    if not resolved_workdir.exists():
        return project_vasp_progress_task(
            {
                "status": "missing",
                "workdir": requested_workdir,
                "resolved_workdir": None,
                "path_status": "missing",
                "files": {},
                "outcar_tail": "",
                "oszicar_tail": "",
                "vasp_err_tail": "",
                "error": {
                    "failure_class": "workdir_missing",
                    "message": "requested VASP workdir does not exist",
                },
            },
            execution_location=TransportExecutionLocation.LOCAL_PROCESS,
            transport=TransportKind.LOCAL_FILESYSTEM,
            target=None,
            client_workdir=str(PROJECT_ROOT),
            path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
        )
    files: JsonDict = {}
    tails: dict[str, str] = {}
    for name in VASP_PROGRESS_FILENAMES:
        path = resolved_workdir / name
        exists = path.exists()
        files[name] = {
            "exists": exists,
            "size": path.stat().st_size if exists and path.is_file() else None,
            "requested_path": str(Path(requested_workdir) / name),
            "resolved_path": str(path.resolve()) if exists else None,
            "path_status": "observed" if exists else "missing",
        }
        if exists and path.is_file() and name in {"OUTCAR", "OSZICAR", "vasp.err"}:
            tails[name] = "\n".join(
                path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
            )
    return project_vasp_progress_task(
        {
            "status": "ok",
            "workdir": requested_workdir,
            "resolved_workdir": str(resolved_workdir),
            "path_status": "observed",
            "files": files,
            "outcar_tail": tails.get("OUTCAR", ""),
            "oszicar_tail": tails.get("OSZICAR", ""),
            "vasp_err_tail": tails.get("vasp.err", ""),
        },
        execution_location=TransportExecutionLocation.LOCAL_PROCESS,
        transport=TransportKind.LOCAL_FILESYSTEM,
        target=None,
        client_workdir=str(PROJECT_ROOT),
        path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
    )


def build_remote_vasp_progress_script(
    workdirs: list[str],
    lines: int,
    *,
    remote_root: str = REMOTE_PROJECT_ROOT,
    include_loop_timing: bool = False,
) -> str:
    script_lines = [
        "set -u",
        'hex_path() { printf "%s" "$1" | od -An -tx1 | tr -d " \\n"; }',
        f"resolved_root=$(readlink -f -- {quote_linux(remote_root)}) || exit 64",
    ]
    for workdir in workdirs:
        script_lines.extend(
            [
                f"requested={quote_linux(workdir)}",
                'requested_hex=$(hex_path "$requested")',
                'if [ -e "$requested" ] || [ -L "$requested" ]; then',
                '  if ! resolved_workdir=$(readlink -f -- "$requested"); then',
                "    printf '__CHEM_TASK_META__|%s|failed||remote_path_resolution_failed\\n' \"$requested_hex\"",
                "    continue",
                "  fi",
                "else",
                '  parent=$(dirname -- "$requested")',
                '  leaf=$(basename -- "$requested")',
                '  if ! resolved_parent=$(readlink -f -- "$parent"); then',
                "    printf '__CHEM_TASK_META__|%s|failed||remote_path_resolution_failed\\n' \"$requested_hex\"",
                "    continue",
                "  fi",
                '  resolved_workdir="$resolved_parent/$leaf"',
                "fi",
                'case "$resolved_workdir" in',
                '  "$resolved_root"|"$resolved_root"/*) ;;',
                "  *) printf '__CHEM_TASK_META__|%s|failed||remote_path_root_escape\\n' \"$requested_hex\"; continue ;;",
                "esac",
                'if [ ! -d "$resolved_workdir" ]; then',
                "  printf '__CHEM_TASK_META__|%s|missing||remote_workdir_missing\\n' \"$requested_hex\"",
                "  continue",
                "fi",
                'probe_workdir="$resolved_workdir"',
                'has_progress_file=0',
                f"for f in {' '.join(VASP_PROGRESS_FILENAMES)}; do",
                '  if [ -f "$probe_workdir/$f" ]; then has_progress_file=1; break; fi',
                'done',
                'if [ "$has_progress_file" -eq 0 ]; then',
                '  candidate_paths=$(find "$resolved_workdir" -mindepth 1 -maxdepth 2 -type d -print 2>/dev/null | while IFS= read -r candidate; do',
                '    for f in OUTCAR OSZICAR vasp.err CONTCAR vasprun.xml; do',
                '      if [ -f "$candidate/$f" ]; then printf "%s\\n" "$candidate"; break; fi',
                '    done',
                '  done | sort -u)',
                '  candidate_count=$(printf "%s\\n" "$candidate_paths" | sed "/^$/d" | wc -l | tr -d " ")',
                '  if [ "$candidate_count" -gt 1 ]; then',
                '    printf \'__CHEM_TASK_META__|%s|failed||progress_scope_ambiguous\\n\' "$requested_hex"',
                '    while IFS= read -r candidate; do [ -n "$candidate" ] && printf \'__CHEM_CANDIDATE__|%s\\n\' "$(hex_path "$candidate")"; done <<EOF',
                '$candidate_paths',
                'EOF',
                '    # Keep the task failed; do not select an arbitrary candidate.',
                '    has_progress_file=1',
                '    resolved_workdir=""',
                '  elif [ "$candidate_count" -eq 1 ]; then',
                '    probe_workdir=$(printf "%s\\n" "$candidate_paths" | sed -n "1p")',
                '    has_progress_file=1',
                '  fi',
                'fi',
                'if [ "${candidate_count:-0}" -le 1 ]; then',
                '  resolved_workdir="$probe_workdir"',
                '  resolved_hex=$(hex_path "$resolved_workdir")',
                '  printf \'__CHEM_TASK_META__|%s|observed|%s|\\n\' "$requested_hex" "$resolved_hex"',
                'fi',
                'if [ "${candidate_count:-0}" -le 1 ]; then',
                f"for f in {' '.join(VASP_PROGRESS_FILENAMES)}; do",
                '  file_path="$resolved_workdir/$f"',
                '  if [ -f "$file_path" ]; then',
                '    if ! resolved_file=$(readlink -f -- "$file_path"); then',
                "      printf '__CHEM_FILE_META__|%s|failed|||remote_path_resolution_failed\\n' \"$f\"",
                "      continue",
                "    fi",
                '    case "$resolved_file" in',
                '      "$resolved_root"|"$resolved_root"/*) ;;',
                "      *) printf '__CHEM_FILE_META__|%s|failed|||remote_path_root_escape\\n' \"$f\"; continue ;;",
                "    esac",
                '    read -r size mtime <<< "$(stat -c \'%s %Y\' -- "$resolved_file")"',
                '    file_hex=$(hex_path "$resolved_file")',
                '    printf \'__CHEM_FILE_META__|%s|observed|%s|%s||%s\\n\' "$f" "$size" "$file_hex" "$mtime"',
                "  else",
                "    printf '__CHEM_FILE_META__|%s|missing|||remote_file_missing\\n' \"$f\"",
                "  fi",
                "done",
                'fi',
                'if [ "${candidate_count:-0}" -le 1 ]; then',
                "for f in OUTCAR OSZICAR vasp.err; do",
                '  file_path="$resolved_workdir/$f"',
                '  if [ -f "$file_path" ]; then',
                '    resolved_file=$(readlink -f -- "$file_path") || continue',
                '    case "$resolved_file" in',
                '      "$resolved_root"|"$resolved_root"/*) ;;',
                "      *) continue ;;",
                "    esac",
                "    printf '__CHEM_TAIL__|%s\\n' \"$f\"",
                f'    tail -n {lines} -- "$resolved_file" | tail -c {VASP_PROGRESS_TAIL_MAX_BYTES}',
                "    printf '\\n__CHEM_ENDTAIL__\\n'",
                *(
                    [
                        '    if [ "$f" = OUTCAR ]; then',
                        '      tail -c 1048576 -- "$resolved_file" | grep -E "^[[:space:]]*LOOP:[[:space:]]+cpu time" | tail -n 1 | cut -c 1-256 | sed "s/^/__CHEM_LATEST_LOOP__|/"',
                        '      tail -c 1048576 -- "$resolved_file" | grep -E "Iteration[[:space:]]+[0-9]+\\([[:space:]]*[0-9]+[[:space:]]*\\)" | tail -n 1 | cut -c 1-256 | sed "s/^/__CHEM_LATEST_ITERATION__|/"',
                        '      head -c 65536 -- "$resolved_file" | grep -m 1 -E "NELM[[:space:]]*=[[:space:]]*[0-9]+" | cut -c 1-256 | sed "s/^/__CHEM_NELM__|/"',
                        "    fi",
                    ]
                    if include_loop_timing
                    else []
                ),
                "  fi",
                "done",
                'fi',
            ]
        )
    return "\n".join(script_lines)


def parse_remote_vasp_progress(stdout: str) -> list[JsonDict]:
    tasks: list[JsonDict] = []
    current: JsonDict | None = None
    current_tail: str | None = None
    tail_lines: list[str] = []
    for line in stdout.splitlines():
        if current is not None and current_tail:
            if line == "__CHEM_ENDTAIL__":
                if current_tail == "OUTCAR":
                    current["outcar_tail"] = "\n".join(tail_lines).removesuffix("\n")
                elif current_tail == "OSZICAR":
                    current["oszicar_tail"] = "\n".join(tail_lines).removesuffix("\n")
                elif current_tail == "vasp.err":
                    current["vasp_err_tail"] = "\n".join(tail_lines).removesuffix("\n")
                current_tail = None
                tail_lines = []
            else:
                tail_lines.append(line)
            continue
        if current is not None and line.startswith("__CHEM_LATEST_LOOP__|"):
            current["latest_outcar_loop"] = line.split("|", 1)[1]
            continue
        if line.startswith("__CHEM_TASK_META__|"):
            if current is not None:
                tasks.append(current)
            parts = line.split("|", 4)
            if len(parts) != 5:
                current = None
                continue
            _tag, requested_hex, path_status, resolved_hex, failure_class = parts
            try:
                workdir = bytes.fromhex(requested_hex).decode("utf-8")
                resolved_workdir = (
                    bytes.fromhex(resolved_hex).decode("utf-8") if resolved_hex else None
                )
                status = TransportPathStatus(path_status)
            except (UnicodeDecodeError, ValueError):
                current = None
                continue
            current = {
                "status": "ok"
                if status == TransportPathStatus.OBSERVED
                else "missing"
                if status == TransportPathStatus.MISSING
                else "failed",
                "workdir": workdir,
                "resolved_workdir": resolved_workdir,
                "path_status": status.value,
                "path_source": "remote_probe",
                "files": {},
                "outcar_tail": "",
                "oszicar_tail": "",
                "vasp_err_tail": "",
            }
            if status != TransportPathStatus.OBSERVED:
                current["error"] = {
                    "failure_class": failure_class
                    or (
                        "workdir_missing"
                        if status == TransportPathStatus.MISSING
                        else "remote_progress_path_probe_failed"
                    ),
                    "message": "remote VASP progress workdir observation did not complete",
                }
            current_tail = None
            tail_lines = []
            continue
        if line.startswith("__CHEM_CANDIDATE__|"):
            if current is None:
                continue
            encoded = line.split("|", 1)[1]
            try:
                candidate = bytes.fromhex(encoded).decode("utf-8")
            except (UnicodeDecodeError, ValueError):
                continue
            current.setdefault("candidate_workdirs", []).append(candidate)
            continue
        if line.startswith("__CHEM_TASK__|"):
            if current is not None:
                tasks.append(current)
            workdir = line.split("|", 1)[1]
            current = {
                "status": "ok",
                "workdir": workdir,
                "resolved_workdir": workdir,
                "path_status": "observed",
                "path_source": "legacy_fixture",
                "files": {},
                "outcar_tail": "",
                "oszicar_tail": "",
                "vasp_err_tail": "",
            }
            current_tail = None
            tail_lines = []
            continue
        if current is None:
            continue
        if line.startswith("__CHEM_FILE_META__|"):
            parts = line.split("|", 6)
            if len(parts) < 6:
                continue
            _tag, name, path_status, size, resolved_hex, failure_class = parts[:6]
            if name not in VASP_PROGRESS_FILENAMES:
                continue
            try:
                status = TransportPathStatus(path_status)
                resolved_path = (
                    bytes.fromhex(resolved_hex).decode("utf-8") if resolved_hex else None
                )
            except (UnicodeDecodeError, ValueError):
                continue
            file_payload: JsonDict = {
                "exists": True
                if status == TransportPathStatus.OBSERVED
                else False
                if status == TransportPathStatus.MISSING
                else None,
                "size": int(size) if size.isdigit() else None,
                "requested_path": posixpath.join(str(current["workdir"]), name),
                "resolved_path": resolved_path,
                "path_status": status.value,
            }
            if len(parts) == 7 and parts[6].isdigit() and status == TransportPathStatus.OBSERVED:
                file_payload["mtime_epoch_seconds"] = int(parts[6])
            if status == TransportPathStatus.FAILED:
                file_payload["error"] = {
                    "failure_class": failure_class or "remote_progress_file_probe_failed",
                    "message": "remote VASP progress file observation failed",
                }
            current["files"][name] = file_payload
            continue
        if line.startswith("__CHEM_LATEST_ITERATION__|"):
            current["latest_outcar_iteration"] = line.split("|", 1)[1][:256]
            continue
        if line.startswith("__CHEM_NELM__|"):
            current["outcar_nelm"] = line.split("|", 1)[1][:256]
            continue
        if line.startswith("__CHEM_FILE__|"):
            _, path, size = line.split("|", 2)
            name = path.rsplit("/", 1)[-1]
            current["files"][name] = {
                "exists": size != "MISSING",
                "size": int(size) if size.isdigit() else None,
                "requested_path": path,
                "resolved_path": path if size != "MISSING" else None,
                "path_status": "observed" if size != "MISSING" else "missing",
            }
            continue
        if line.startswith("__CHEM_TAIL__|"):
            current_tail = line.split("|", 1)[1]
            tail_lines = []
            continue
    if current is not None:
        tasks.append(current)
    return tasks


def ensure_vasp_progress_task_coverage(
    requested_workdirs: list[str], parsed_tasks: list[JsonDict]
) -> list[JsonDict]:
    by_workdir = {str(task.get("workdir")): task for task in parsed_tasks}
    covered = []
    for workdir in requested_workdirs:
        task = by_workdir.get(str(workdir))
        if task is None:
            task = {
                "status": "failed",
                "workdir": str(workdir),
                "resolved_workdir": None,
                "path_status": "failed",
                "files": {},
                "outcar_tail": "",
                "oszicar_tail": "",
                "vasp_err_tail": "",
                "error": {
                    "failure_class": "remote_progress_missing_row",
                    "message": "remote progress command did not return a row for this workdir",
                },
            }
        else:
            task.setdefault("status", "ok")
        covered.append(task)
    return covered
