from __future__ import annotations

import re
from pathlib import Path

from chem_mcp_shared import (
    REMOTE_DEFAULT_TARGET,
    REMOTE_PROFILE_ID,
    REMOTE_TARGET_ALIASES,
    JsonDict,
    normalize_remote_target,
    optional_string,
    quote_linux,
    quote_linux_args,
    run_remote_process,
    run_remote_snapshot_process,
)


def remote_slurm_queue(arguments: JsonDict) -> JsonDict:
    project_filter = optional_string(arguments.get("project_filter"))
    engine = optional_string(arguments.get("engine"))
    job_name_prefix = optional_string(arguments.get("job_name_prefix"))
    workdir_prefix = optional_string(arguments.get("workdir_prefix"))
    user = optional_string(arguments.get("user"))
    states = {str(state).upper() for state in arguments.get("states") or []}
    command = "squeue -h -o '%i|%P|%j|%u|%T|%M|%D|%R|%Z'"
    stdout, execution = remote_text_or_fixture(
        arguments,
        command,
        tool_id="squeue",
        side_effect_level="P3_remote_probe",
    )
    jobs = parse_squeue_rows(stdout)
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
    return {
        "status": "ok" if execution.get("status") in {"fixture", "completed"} else "failed",
        "target": optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET,
        "filters": {
            "project_filter": project_filter,
            "engine": engine,
            "job_name_prefix": job_name_prefix,
            "workdir_prefix": workdir_prefix,
            "user": user,
            "states": sorted(states),
        },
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
    nodes = parse_sinfo_rows(stdout)
    partition_topology = load_partition_topology(arguments)
    if requested_nodes:
        wanted = set(requested_nodes)
        nodes = [node for node in nodes if str(node.get("node")) in wanted]
    if dedupe:
        nodes = dedupe_sinfo_nodes(nodes)
    apply_partition_topology(nodes, partition_topology)
    if full_node_only:
        nodes = [node for node in nodes if node_is_full_node_eligible(node)]
    return {
        "status": "ok" if execution.get("status") in {"fixture", "completed"} else "failed",
        "target": optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET,
        "nodes": nodes,
        "groups": group_nodes_by_cpu_count(nodes),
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
            continue
        if bool(arguments.get("include_sacct")):
            sacct_command = quote_linux_args(
                [
                    "sacct",
                    "-j",
                    job_id,
                    "--format=JobID,JobName,State,ExitCode,NodeList,WorkDir",
                    "-P",
                    "-n",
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
    backend = str(arguments.get("backend") or "remote").lower()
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
    backend = str(arguments.get("backend") or "remote").lower()
    workdirs = [str(path) for path in arguments.get("workdirs") or []]
    lines = int(arguments.get("lines") or 80)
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
    remote_script = build_remote_vasp_progress_script(workdirs, lines)
    stdout, execution = remote_text_or_fixture(
        arguments,
        "bash -lc " + quote_linux(remote_script),
        tool_id="remote-vasp-progress",
        side_effect_level="P3_remote_read",
        preserve_stdout=True,
    )
    return {
        "status": "ok" if execution.get("status") in {"fixture", "completed"} else "failed",
        "backend": backend,
        "target": optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET,
        "tasks": ensure_vasp_progress_task_coverage(workdirs, parse_remote_vasp_progress(stdout)),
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
    result = runner(
        target=normalize_remote_target(optional_string(arguments.get("target"))),
        remote_command=remote_command,
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=tool_id,
        side_effect_level=side_effect_level,
    )
    return str(result.get("stdout") or ""), compact_process_result(result)


def remote_targets(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "default_target": REMOTE_DEFAULT_TARGET,
        "targets": [REMOTE_PROFILE_ID],
        "target_aliases": dict(REMOTE_TARGET_ALIASES),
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


def parse_squeue_rows(stdout: str) -> list[JsonDict]:
    jobs: list[JsonDict] = []
    keys = ["job_id", "partition", "name", "user", "state", "time", "nodes", "reason", "workdir"]
    for line in stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("|")
        if len(parts) < len(keys):
            continue
        row = {key: parts[index].strip() for index, key in enumerate(keys)}
        jobs.append(row)
    return jobs


def queue_job_matches_engine(job: JsonDict, engine: str) -> bool:
    normalized = engine.strip().lower().replace("-", "_")
    haystack = " ".join(str(job.get(key, "")) for key in ["name", "partition", "workdir"]).lower()
    if normalized in {"gaussian", "g16", "gauss"}:
        return any(token in haystack for token in ["gaussian", "g16", ".gjf", ".com"])
    if normalized == "vasp":
        return any(token in haystack for token in ["vasp", "potcar", "incar"])
    return normalized in haystack


def parse_sinfo_rows(stdout: str) -> list[JsonDict]:
    nodes: list[JsonDict] = []
    keys = ["node", "state", "cpus", "cpu_state", "reason"]
    for line in stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("|")
        if len(parts) < 4:
            continue
        node_names = expand_sinfo_nodelist(parts[0].strip())
        if not node_names:
            node_names = [parts[0].strip()]
        row = {
            key: parts[index].strip() if index < len(parts) else ""
            for index, key in enumerate(keys)
        }
        for node_name in node_names:
            expanded = dict(row)
            expanded["node"] = node_name
            nodes.append(expanded)
    return nodes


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
            }
        )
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
    blockers: list[str] = []
    if normalize_remote_path(actual_workdir) != normalize_remote_path(command_workdir):
        blockers.append("slurm_workdir_mismatch")
    stdio_paths = [str(job.get(key) or "") for key in ["StdOut", "StdErr"]]
    stdio_paths = [path for path in stdio_paths if path]
    if stdio_paths and any(not remote_path_under(path, command_workdir) for path in stdio_paths):
        blockers.append("slurm_stdio_outside_command_workdir")
    if not blockers:
        return
    job["failure_class"] = "submission_wrapper_failure"
    job["blockers"] = sorted({str(item) for item in [*job.get("blockers", []), *blockers]})
    job["expected_workdir_from_command"] = command_workdir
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


def local_vasp_progress(workdir: Path, *, lines: int) -> JsonDict:
    workdir = workdir.resolve()
    if not workdir.exists():
        return {
            "status": "missing",
            "workdir": str(workdir),
            "files": {},
            "outcar_tail": "",
            "oszicar_tail": "",
            "vasp_err_tail": "",
            "error": {
                "failure_class": "workdir_missing",
                "message": "requested VASP workdir does not exist",
            },
        }
    files = {}
    tails: dict[str, str] = {}
    for name in ["OUTCAR", "OSZICAR", "vasp.err", "CONTCAR", "vasprun.xml"]:
        path = workdir / name
        exists = path.exists()
        files[name] = {
            "exists": exists,
            "size": path.stat().st_size if exists and path.is_file() else None,
        }
        if exists and path.is_file() and name in {"OUTCAR", "OSZICAR", "vasp.err"}:
            tails[name] = "\n".join(
                path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
            )
    return {
        "status": "ok",
        "workdir": str(workdir),
        "files": files,
        "outcar_tail": tails.get("OUTCAR", ""),
        "oszicar_tail": tails.get("OSZICAR", ""),
        "vasp_err_tail": tails.get("vasp.err", ""),
    }


def build_remote_vasp_progress_script(workdirs: list[str], lines: int) -> str:
    script_lines = ["set -e"]
    for workdir in workdirs:
        quoted_workdir = quote_linux(workdir)
        script_lines.extend(
            [
                f"echo '__CHEM_TASK__|{workdir}'",
                "for f in OUTCAR OSZICAR vasp.err CONTCAR vasprun.xml; do",
                f"  if [ -f {quoted_workdir}/$f ]; then stat -c '__CHEM_FILE__|%n|%s' {quoted_workdir}/$f; else echo \"__CHEM_FILE__|{workdir}/$f|MISSING\"; fi",
                "done",
                f"for f in OUTCAR OSZICAR vasp.err; do if [ -f {quoted_workdir}/$f ]; then echo \"__CHEM_TAIL__|$f\"; tail -n {lines} {quoted_workdir}/$f; echo '__CHEM_ENDTAIL__'; fi; done",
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
                    current["outcar_tail"] = "\n".join(tail_lines)
                elif current_tail == "OSZICAR":
                    current["oszicar_tail"] = "\n".join(tail_lines)
                elif current_tail == "vasp.err":
                    current["vasp_err_tail"] = "\n".join(tail_lines)
                current_tail = None
                tail_lines = []
            else:
                tail_lines.append(line)
            continue
        if line.startswith("__CHEM_TASK__|"):
            if current is not None:
                tasks.append(current)
            workdir = line.split("|", 1)[1]
            current = {
                "workdir": workdir,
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
        if line.startswith("__CHEM_FILE__|"):
            _, path, size = line.split("|", 2)
            name = Path(path).name
            current["files"][name] = {
                "exists": size != "MISSING",
                "size": int(size) if size.isdigit() else None,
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
                "status": "missing",
                "workdir": str(workdir),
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
