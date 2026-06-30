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
        "filters": {"project_filter": project_filter, "user": user, "states": sorted(states)},
        "jobs": jobs,
        "execution": execution,
        "boundary": "parsed Slurm queue snapshot only",
        "can_promote_to_success": False,
    }


def remote_node_status(arguments: JsonDict) -> JsonDict:
    requested_nodes = [str(node) for node in arguments.get("nodes") or []]
    command = "sinfo -h -N -o '%N|%t|%c|%C|%E'"
    stdout, execution = remote_text_or_fixture(
        arguments,
        command,
        tool_id="sinfo",
        side_effect_level="P3_remote_probe",
    )
    nodes = parse_sinfo_rows(stdout)
    if requested_nodes:
        wanted = set(requested_nodes)
        nodes = [node for node in nodes if str(node.get("node")) in wanted]
    return {
        "status": "ok" if execution.get("status") in {"fixture", "completed"} else "failed",
        "target": optional_string(arguments.get("target")) or REMOTE_DEFAULT_TARGET,
        "nodes": nodes,
        "execution": execution,
        "boundary": "parsed Slurm node snapshot only",
        "can_promote_to_success": False,
    }


def remote_job_detail(arguments: JsonDict) -> JsonDict:
    job_ids = [str(job_id) for job_id in arguments.get("job_ids") or []]
    if not job_ids:
        raise ValueError("job_ids cannot be empty")
    stdout_parts: list[str] = []
    executions: list[JsonDict] = []
    for job_id in job_ids:
        command = quote_linux_args(["scontrol", "show", "job", job_id, "-o"])
        stdout, execution = remote_text_or_fixture(
            arguments,
            command,
            tool_id="scontrol",
            side_effect_level="P3_remote_probe",
        )
        stdout_parts.append(stdout)
        executions.append(execution)
    jobs = parse_scontrol_jobs("\n".join(stdout_parts))
    ok = all(execution.get("status") in {"fixture", "completed"} for execution in executions)
    return {
        "status": "ok" if ok else "failed",
        "target": normalize_remote_target(optional_string(arguments.get("target"))),
        "job_ids": job_ids,
        "jobs": jobs,
        "execution": merge_job_detail_executions(executions),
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


def merge_job_detail_executions(executions: list[JsonDict]) -> JsonDict:
    return {
        "status": "completed"
        if all(execution.get("status") in {"fixture", "completed"} for execution in executions)
        else "failed",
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


def parse_sinfo_rows(stdout: str) -> list[JsonDict]:
    nodes: list[JsonDict] = []
    keys = ["node", "state", "cpus", "cpu_state", "reason"]
    for line in stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("|")
        if len(parts) < 4:
            continue
        row = {
            key: parts[index].strip() if index < len(parts) else ""
            for index, key in enumerate(keys)
        }
        nodes.append(row)
    return nodes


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
