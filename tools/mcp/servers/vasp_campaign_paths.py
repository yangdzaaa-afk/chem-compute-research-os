"""Campaign task discovery, manifest paths and scheduler binding."""

from __future__ import annotations

import json
from pathlib import Path

from chem_mcp_shared import JsonDict, optional_string, quote_linux, run_remote_process

from servers import vasp_remote_audit
from servers.vasp_remote_audit import remote_path_name, safe_snapshot_dir_name


def resolve_campaign_task_dirs(arguments: JsonDict) -> list[Path]:
    task_dirs = [Path(str(path)).resolve() for path in arguments.get("task_dirs") or []]
    manifest_path = optional_string(arguments.get("manifest_path"))
    if manifest_path:
        task_dirs.extend(read_campaign_manifest_task_dirs(Path(manifest_path).resolve()))
    if not task_dirs:
        project_root = Path(str(arguments["project_root"])).resolve()
        task_dirs = [
            path
            for path in sorted(project_root.iterdir())
            if path.is_dir() and looks_like_vasp_task_dir(path)
        ]
    return list(dict.fromkeys(task_dirs))


def resolve_remote_campaign_task_dirs(
    arguments: JsonDict, snapshot_parent: Path, target: str
) -> list[str]:
    from servers.vasp_values import path_parent

    manifest_path = optional_string(arguments.get("manifest_path"))
    base = optional_string(arguments.get("project_root")) or (
        path_parent(manifest_path) if manifest_path else ""
    )
    task_dirs = [
        normalize_vasp_workdir_reference(base, str(path)) if base else str(path)
        for path in arguments.get("task_dirs") or []
    ]
    if manifest_path:
        manifest_text = read_campaign_manifest_text(arguments, snapshot_parent, target)
        task_dirs.extend(read_campaign_manifest_task_dirs_from_text(manifest_text, manifest_path))
    if not task_dirs and arguments.get("project_root"):
        task_dirs.extend(discover_remote_vasp_task_dirs(arguments, target))
    return list(dict.fromkeys(task_dirs))


def snapshot_remote_single_vasp_workdir(
    *,
    source_workdir: str,
    target: str,
    fixture_mode: str | None,
    max_file_bytes: int,
    prefix: str,
    remote_root: str | None = None,
) -> JsonDict:
    import tempfile

    from servers.vasp_compute_audit import collect_task_dependencies, read_vasp_metadata

    # Resolve so macOS /var -> /private/var matches paths resolved elsewhere.
    snapshot_parent = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    return vasp_remote_audit.snapshot_remote_vasp_workdir(
        source_workdir=source_workdir,
        snapshot_root=snapshot_parent / safe_snapshot_dir_name(remote_path_name(source_workdir)),
        target=target,
        fixture_mode=fixture_mode,
        max_file_bytes=max_file_bytes,
        read_metadata=read_vasp_metadata,
        collect_dependencies=collect_task_dependencies,
        arguments={},
        remote_root=remote_root,
    )


def read_campaign_manifest_text(arguments: JsonDict, snapshot_parent: Path, target: str) -> str:
    from servers.vasp_values import path_name, path_parent

    manifest_path = str(arguments["manifest_path"])
    if optional_string(arguments.get("remote_fixture_mode")) == "local_snapshot":
        return Path(manifest_path).read_text(encoding="utf-8", errors="replace")
    manifest_dir = path_parent(manifest_path)
    manifest_name = path_name(manifest_path)
    from chem_mcp_shared import fetch_remote_file_snapshot

    result = fetch_remote_file_snapshot(
        source_workdir=manifest_dir,
        filenames=[manifest_name],
        target=target,
        destination=snapshot_parent / "manifest",
        max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
        timeout_seconds=60,
        tool_id="remote-vasp-campaign-manifest",
    )
    local_manifest = snapshot_parent / "manifest" / manifest_name
    if result.get("status") != "completed" or not local_manifest.exists():
        raise RuntimeError(f"cannot read remote campaign manifest: {manifest_path}")
    return local_manifest.read_text(encoding="utf-8", errors="replace")


def read_campaign_manifest_task_dirs_from_text(text: str, manifest_path: str) -> list[str]:
    from servers.vasp_values import path_parent

    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        data = json.loads(text)
        raw_tasks = (
            data.get("tasks") or data.get("task_dirs") or [] if isinstance(data, dict) else data
        )
        return manifest_task_dirs_from_records(raw_tasks, path_parent(manifest_path))
    return read_delimited_campaign_manifest_task_dirs(text, path_parent(manifest_path))


def read_campaign_manifest_task_dirs(path: Path) -> list[Path]:
    task_dirs = read_campaign_manifest_task_dirs_from_text(
        path.read_text(encoding="utf-8", errors="replace"), str(path)
    )
    return [Path(task_dir).resolve() for task_dir in task_dirs]


def manifest_task_dirs_from_records(raw_tasks: object, base: str) -> list[str]:
    task_dirs = []
    if isinstance(raw_tasks, list):
        for raw in raw_tasks:
            raw_path = raw.get("workdir") if isinstance(raw, dict) else raw
            if raw_path:
                task_dirs.append(normalize_vasp_workdir_reference(base, str(raw_path)))
    return task_dirs


def read_delimited_campaign_manifest_task_dirs(text: str, base: str) -> list[str]:
    lines = [
        line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")
    ]
    if not lines:
        return []
    delimiter = "\t" if "\t" in lines[0] else ","
    headers = [part.strip() for part in lines[0].split(delimiter)]
    preferred_columns = {
        "workdir",
        "work_dir",
        "path",
        "dir",
        "directory",
        "output",
        "output_dir",
        "output_path",
        "workdir_path",
    }
    workdir_index = next(
        (index for index, header in enumerate(headers) if header.lower() in preferred_columns),
        None,
    )
    if workdir_index is None:
        return [
            normalize_vasp_workdir_reference(base, line.split(delimiter)[0].strip())
            for line in lines[1:]
        ]
    task_dirs = []
    for line in lines[1:]:
        parts = [part.strip() for part in line.split(delimiter)]
        if len(parts) > workdir_index and parts[workdir_index]:
            task_dirs.append(normalize_vasp_workdir_reference(base, parts[workdir_index]))
    return task_dirs


def summarize_vasp_campaign_tasks(tasks: list[JsonDict]) -> JsonDict:
    summary = {
        state: 0
        for state in [
            "finished",
            "running",
            "pending",
            "running_pending",
            "continuable",
            "not_started",
            "blocked",
        ]
    }
    for task in tasks:
        summary[str(task["state"])] = summary.get(str(task["state"]), 0) + 1
    return summary


def remote_squeue_jobs_for_campaign(arguments: JsonDict, target: str) -> list[JsonDict]:
    fixture_stdout = arguments.get("fixture_squeue_stdout")
    if fixture_stdout is not None:
        from servers import remote_cluster

        return remote_cluster.parse_squeue_rows(str(fixture_stdout))
    if not arguments.get("include_scheduler_state"):
        return []
    from servers import remote_cluster

    payload = remote_cluster.remote_slurm_queue(
        {
            "target": target,
            "project_filter": optional_string(arguments.get("project_root"))
            or optional_string(arguments.get("manifest_path"))
            or "",
            "timeout_seconds": int(arguments.get("scheduler_timeout_seconds") or 30),
        }
    )
    if payload.get("status") != "ok":
        return []
    return list(payload.get("jobs") or [])


def apply_scheduler_state_to_campaign_tasks(
    tasks: list[JsonDict], jobs: list[JsonDict], *, add_scheduler_only_tasks: bool = False
) -> None:
    from servers.vasp_campaign_classification import (
        infer_campaign_task_family_from_path,
        next_vasp_stage_action,
    )
    from servers.vasp_values import path_name

    known_workdirs = {
        normalize_scheduler_workdir(str(task.get("source_workdir") or task.get("workdir") or ""))
        for task in tasks
    }
    for task in tasks:
        match = matching_scheduler_job(task, jobs)
        if not match:
            continue
        state = str(match.get("state") or "").upper()
        task["scheduler_state"] = state
        task["scheduler_job_id"] = match.get("job_id")
        task["scheduler_job_name"] = match.get("name")
        task_workdir = normalize_scheduler_workdir(
            str(task.get("source_workdir") or task.get("workdir") or "")
        )
        if task_workdir:
            known_workdirs.add(task_workdir)
        if task.get("state") == "blocked" and (
            task.get("remote_error")
            or {"remote_summary_failed", "campaign_family_input_failed"}.intersection(
                task.get("stderr_markers") or []
            )
        ):
            continue
        if state in {"RUNNING", "R"}:
            task["state"] = "running"
        elif state in {"PENDING", "PD", "CONFIGURING", "COMPLETING"}:
            task["state"] = "pending"
    if not add_scheduler_only_tasks:
        return
    for job in jobs:
        job_workdir = normalize_scheduler_workdir(str(job.get("workdir") or ""))
        if not job_workdir or job_workdir in known_workdirs:
            continue
        if not scheduler_job_belongs_to_campaign(job_workdir, known_workdirs):
            continue
        state = str(job.get("state") or "").upper()
        if state not in {"RUNNING", "R", "PENDING", "PD", "CONFIGURING", "COMPLETING"}:
            continue
        task_state = "running" if state in {"RUNNING", "R"} else "pending"
        task_family = infer_campaign_task_family_from_path(job_workdir)
        tasks.append(
            {
                "name": path_name(job_workdir),
                "workdir": job_workdir,
                "source_workdir": job_workdir,
                "task_family": task_family,
                "state": task_state,
                "action": next_vasp_stage_action(task_state),
                "files": {},
                "warnings": ["scheduler_only_campaign_task"],
                "scheduler_state": state,
                "scheduler_job_id": job.get("job_id"),
                "scheduler_job_name": job.get("name"),
            }
        )
        known_workdirs.add(job_workdir)


def scheduler_job_belongs_to_campaign(job_workdir: str, known_workdirs: set[str]) -> bool:
    return any(
        job_workdir == known
        or job_workdir.startswith(known.rstrip("/") + "/")
        or known.startswith(job_workdir.rstrip("/") + "/")
        for known in known_workdirs
        if known
    )


def matching_scheduler_job(task: JsonDict, jobs: list[JsonDict]) -> JsonDict | None:
    task_workdir = str(task.get("source_workdir") or task.get("workdir") or "")
    task_name = str(task.get("name") or "")
    normalized_task_workdir = normalize_scheduler_workdir(task_workdir)
    for job in jobs:
        job_workdir = normalize_scheduler_workdir(str(job.get("workdir") or ""))
        job_name = str(job.get("name") or "")
        if job_workdir:
            if normalized_task_workdir == job_workdir:
                return job
            continue
        if task_name and job_name and task_name == job_name:
            return job
    return None


def normalize_scheduler_workdir(value: str) -> str:
    return value.replace("\\", "/").rstrip("/")


def merge_remote_file_metadata_into_task(task: JsonDict, remote_files: list[JsonDict]) -> None:
    by_name = {str(item.get("name")): item for item in remote_files}
    for name, file_info in (task.get("files") or {}).items():
        metadata = by_name.get(str(name))
        if not metadata:
            continue
        if metadata.get("exists"):
            file_info["exists"] = True
            if file_info.get("size") is None:
                file_info["size"] = metadata.get("size")
            file_info["remote_reason"] = metadata.get("remote_reason")
            file_info["fetched"] = metadata.get("fetched")


def join_remote_or_local_path(base: str, raw_path: str) -> str:
    from servers.vasp_values import is_absolute_remote_path

    if is_absolute_remote_path(raw_path) or Path(raw_path).is_absolute():
        return raw_path
    if is_absolute_remote_path(base):
        return base.rstrip("/") + "/" + raw_path
    return str(Path(base) / raw_path)


VASP_TASK_FILE_NAMES = {
    "INCAR",
    "POSCAR",
    "POTCAR",
    "KPOINTS",
    "OUTCAR",
    "OSZICAR",
    "CONTCAR",
    "DOSCAR",
    "EIGENVAL",
    "CHGCAR",
    "WAVECAR",
    "vasp.err",
    "vasprun.xml",
}


def normalize_vasp_workdir_reference(base: str, raw_path: str) -> str:
    from servers.vasp_values import path_name, path_parent

    path = join_remote_or_local_path(base, raw_path)
    if path_name(path) in VASP_TASK_FILE_NAMES:
        return path_parent(path)
    return path


def discover_remote_vasp_task_dirs(arguments: JsonDict, target: str) -> list[str]:
    project_root = str(arguments["project_root"])
    command = (
        # Real campaigns commonly group task directories under wave/recovery
        # folders, so the task file is often five levels below project_root.
        # Keep discovery bounded while covering that layout.
        f"find {quote_linux(project_root)} -maxdepth 6 -type f "
        "\\( -name INCAR -o -name POSCAR -o -name OUTCAR -o -name OSZICAR \\) "
        "-printf '%h\\n' 2>/dev/null | sort -u | head -n 500"
    )
    if optional_string(arguments.get("remote_fixture_mode")) == "local_snapshot":
        root = Path(project_root)
        return [
            str(path)
            for path in sorted(root.iterdir())
            if path.is_dir() and looks_like_vasp_task_dir(path)
        ]
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=60,
        tool_id="remote-vasp-campaign-discover",
        side_effect_level="P3_remote_read",
    )
    if result.get("status") != "completed":
        return []
    return [line.strip() for line in str(result.get("stdout") or "").splitlines() if line.strip()]


def looks_like_vasp_task_dir(path: Path) -> bool:
    return any(
        (path / name).exists() for name in ["INCAR", "POSCAR", "POTCAR", "OUTCAR", "OSZICAR"]
    )
