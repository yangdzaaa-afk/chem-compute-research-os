"""Existing monitor request validation, scoped paths and schema values."""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from chem_compute_vasp.scientific_monitor import IntactAdsorbateMonitorProfile
from chem_compute_vasp.scientific_monitor import validate_profile as validate_scientific_profile
from chem_mcp_shared import JsonDict, remote_read_path_blocker
from monitor_notifications import notification_settings
from project_monitor_values import (
    MAX_JOB_IDS,
    MAX_POLL_SECONDS,
    MAX_RUNTIME_SECONDS,
    MAX_TASK_REF_CHARS,
    MAX_TASK_REFS,
    MAX_WORKDIRS,
)
from servers.authorization import assert_no_reparse_path, configured_authorization_context


def _monitor_directory(arguments: JsonDict, monitor_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", monitor_id):
        raise ValueError("monitor_id_invalid")
    if not str(arguments.get("project_root") or "").strip():
        raise ValueError("monitor_project_root_required")
    context = configured_authorization_context(arguments)
    evidence_root = Path(context["evidence_root"]).resolve()
    root = evidence_root / "background-monitors"
    path = root / monitor_id
    assert_no_reparse_path(evidence_root, path)
    return path


def _codex_cli_path() -> str | None:
    candidates = (
        os.environ.get("CODEX_APP_RUNTIME_CLI_PATH"),
        os.environ.get("CODEX_CLI_PATH"),
        shutil.which("codex"),
    )
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate).expanduser()
        if path.is_file() and os.access(path, os.X_OK):
            return str(path.resolve())
    return None


def _codex_thread_id(arguments: JsonDict, *, monitor_kind: str = "vasp") -> str | None:
    raw = arguments.get("codex_thread_id")
    if raw is None and monitor_kind != "slurm":
        # Slurm wakeups must be bound by the MCP request adapter or by an
        # explicit caller argument. A shared MCP process may inherit the
        # desktop process environment, which is not evidence that this
        # submission belongs to that chat. Keep environment fallback only for
        # the legacy VASP monitor compatibility path.
        raw = os.environ.get("CODEX_THREAD_ID")
        if raw is None and monitor_kind == "vasp":
            raw = os.environ.get("CODEX_SESSION_ID")
    if raw is None or not str(raw).strip():
        return None
    value = str(raw).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
        raise ValueError("monitor_codex_thread_id_invalid")
    return value


def _validated_start(arguments: JsonDict) -> JsonDict:
    from chem_mcp_shared import normalize_remote_target

    monitor_kind = str(arguments.get("monitor_kind") or "vasp").strip().lower()
    if monitor_kind not in {"vasp", "slurm"}:
        raise ValueError("monitor_kind_invalid")
    target = str(arguments.get("target") or "").strip()
    if not target:
        raise ValueError("monitor_target_required")
    target = normalize_remote_target(target)
    remote_root = str(arguments.get("remote_root") or "").strip()
    if monitor_kind == "vasp" and (
        not remote_root.startswith("/") or ".." in remote_root.split("/")
    ):
        raise ValueError("monitor_remote_root_absolute_required")
    job_ids = [str(value).strip() for value in arguments.get("job_ids") or []]
    workdirs = [str(value).strip() for value in arguments.get("workdirs") or []]
    if not job_ids:
        raise ValueError("monitor_job_ids_required_for_terminal_detection")
    if len(job_ids) > MAX_JOB_IDS or len(set(job_ids)) != len(job_ids):
        raise ValueError("monitor_job_ids_invalid")
    if any(not re.fullmatch(r"\d+(?:_\d+)?", value) for value in job_ids):
        raise ValueError("monitor_job_ids_invalid")
    if len(workdirs) > MAX_WORKDIRS or len(set(workdirs)) != len(workdirs):
        raise ValueError("monitor_workdirs_invalid")
    if monitor_kind == "slurm" and (workdirs or arguments.get("scientific_profile")):
        raise ValueError("slurm_monitor_does_not_accept_vasp_paths_or_profile")
    if monitor_kind == "vasp" and any(
        remote_read_path_blocker(path, remote_root=remote_root) for path in workdirs
    ):
        raise ValueError("monitor_workdir_outside_remote_root")
    queue_prefix = str(arguments.get("queue_workdir_prefix") or remote_root).strip()
    if monitor_kind == "vasp" and remote_read_path_blocker(
        queue_prefix, remote_root=remote_root
    ):
        raise ValueError("monitor_queue_prefix_outside_remote_root")
    max_seconds = arguments.get("max_seconds", 86400)
    poll_seconds = arguments.get("poll_seconds", min(180, max_seconds) if type(max_seconds) is int else 180)
    stall_after = arguments.get("stall_after", 6)
    walltime_minimum_loops = arguments.get("walltime_minimum_loops", 10)
    notifications = notification_settings(arguments, monitor_kind=monitor_kind)
    if type(poll_seconds) is not int or not 15 <= poll_seconds <= MAX_POLL_SECONDS:
        raise ValueError("monitor_poll_seconds_out_of_range")
    if type(max_seconds) is not int or not poll_seconds <= max_seconds <= MAX_RUNTIME_SECONDS:
        raise ValueError("monitor_max_seconds_out_of_range")
    if monitor_kind == "slurm" and any(
        name in arguments for name in ("stall_after", "walltime_minimum_loops")
    ):
        raise ValueError("slurm_monitor_does_not_accept_vasp_progress_options")
    if monitor_kind == "vasp" and (
        type(stall_after) is not int or not 3 <= stall_after <= 128
    ):
        raise ValueError("monitor_stall_after_out_of_range")
    if monitor_kind == "vasp" and (
        type(walltime_minimum_loops) is not int
        or not 1 <= walltime_minimum_loops <= 100
    ):
        raise ValueError("walltime_minimum_loops_out_of_range")
    scientific_profile = (
        validate_scientific_profile(arguments.get("scientific_profile"), workdirs=workdirs)
        if monitor_kind == "vasp"
        else None
    )
    if scientific_profile is not None and len(job_ids) != 1:
        raise ValueError("science_profile_requires_one_exact_job_id")
    codex_thread_id = _codex_thread_id(arguments, monitor_kind=monitor_kind)
    codex_cli_path = _codex_cli_path() if codex_thread_id else None
    if (monitor_kind == "slurm" or arguments.get("_submission_followup")) and not codex_thread_id:
        raise ValueError("monitor_current_codex_thread_required")
    if codex_thread_id and not codex_cli_path:
        raise ValueError("monitor_codex_cli_unavailable")
    raw_task_refs = arguments.get("task_refs")
    if raw_task_refs is not None:
        if (
            type(raw_task_refs) is not list
            or len(raw_task_refs) > MAX_TASK_REFS
            or any(type(value) is not str or not value.strip() for value in raw_task_refs)
        ):
            raise ValueError("monitor_task_refs_invalid")
        task_refs = list(dict.fromkeys(value.strip() for value in raw_task_refs))
        if len(task_refs) != len(raw_task_refs):
            raise ValueError("monitor_task_refs_invalid")
    else:
        task_ref = str(
            arguments.get("task_ref") or arguments.get("task_record_ref") or arguments.get("task_record_path") or ""
        ).strip()
        task_refs = [task_ref] if task_ref else []
    if any(len(value) > 4096 for value in task_refs) or sum(map(len, task_refs)) > MAX_TASK_REF_CHARS:
        raise ValueError("monitor_task_ref_invalid")
    return {
        "monitor_kind": monitor_kind,
        "target": target,
        "remote_root": remote_root or None,
        "queue_workdir_prefix": queue_prefix or None,
        "job_ids": job_ids,
        "workdirs": workdirs,
        "task_ref": task_refs[0] if task_refs else None,
        "task_refs": task_refs,
        "poll_seconds": poll_seconds,
        "max_seconds": max_seconds,
        "stall_after": stall_after,
        "walltime_minimum_loops": walltime_minimum_loops,
        **notifications,
        "scientific_profile": (
            scientific_profile.model_dump(mode="json")
            if scientific_profile is not None
            else None
        ),
        "codex_thread_id": codex_thread_id,
        "codex_cli_path": codex_cli_path,
    }


def _scientific_profile_schema(*, schema_path: str = "#/properties/scientific_profile") -> JsonDict:
    schema = IntactAdsorbateMonitorProfile.model_json_schema()

    def rebase(value):
        if isinstance(value, dict):
            return {
                key: (
                    child.replace(
                        "#/$defs/", schema_path + "/$defs/"
                    )
                    if key == "$ref" and isinstance(child, str)
                    else rebase(child)
                )
                for key, child in value.items()
            }
        if isinstance(value, list):
            return [rebase(item) for item in value]
        return value

    return rebase(schema)
