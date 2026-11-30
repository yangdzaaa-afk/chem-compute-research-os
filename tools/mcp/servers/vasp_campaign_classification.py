"""Existing local and remote VASP campaign state classification."""

from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path

from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_compute_vasp.daily_inputs import parse_toten_energy as parse_toten_energy
from chem_compute_vasp.daily_inputs import summarize_outcar_tail as summarize_outcar_tail
from chem_compute_vasp.text_output import parse_poscar_summary, parse_vasp_stderr, read_bounded
from chem_mcp_shared import JsonDict, normalize_remote_target, optional_string

from servers import vasp_remote_audit
from servers.vasp_remote_audit import remote_path_name, safe_snapshot_dir_name


def classify_vasp_campaign(arguments: JsonDict) -> JsonDict:
    from servers.vasp_values import is_remote_backend, resolve_vasp_backend

    backend = resolve_vasp_backend(arguments)
    if is_remote_backend(backend):
        return classify_vasp_campaign_remote(arguments)
    return classify_vasp_campaign_local(arguments)


def classify_vasp_campaign_local(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_paths import (
        resolve_campaign_task_dirs,
        summarize_vasp_campaign_tasks,
    )

    task_dirs = resolve_campaign_task_dirs(arguments)
    finish_policy = dict(arguments.get("finish_policy") or {})
    tasks = [classify_vasp_task_dir(path, finish_policy) for path in task_dirs]
    return {
        "status": "ok",
        "backend": "local",
        "project_root": optional_string(arguments.get("project_root")),
        "manifest_path": optional_string(arguments.get("manifest_path")),
        "count": len(tasks),
        "summary": summarize_vasp_campaign_tasks(tasks),
        "tasks": tasks,
        "finish_policy": finish_policy,
    }


def classify_vasp_campaign_dag(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_paths import join_remote_or_local_path
    from servers.vasp_values import resolve_vasp_backend

    campaign = classify_vasp_campaign(arguments)
    stage_rules = normalize_vasp_stage_rules(
        arguments.get("stage_rules"),
        include_defaults=bool(arguments.get("include_default_derived_stages")),
    )
    finish_policy = dict(arguments.get("finish_policy") or {})
    backend = str(campaign.get("backend") or resolve_vasp_backend(arguments))
    target = normalize_remote_target(
        optional_string(campaign.get("target") or arguments.get("target"))
    )
    tasks = []
    summary = empty_vasp_stage_summary()
    for task in campaign.get("tasks", []):
        main_workdir = str(task.get("source_workdir") or task.get("workdir") or "")
        main_classify_workdir = str(task.get("snapshot_workdir") or task.get("workdir") or "")
        main_family = normalize_task_family(str(task.get("task_family") or "relax"))
        main_stage = build_vasp_stage_record(
            stage=canonical_main_stage_for_family(main_family),
            workdir=main_workdir,
            task_family=main_family,
            state=str(task.get("state") or "unknown"),
            parent_stage=None,
            task_payload=task,
            finish_policy=finish_policy,
        )
        stages = [main_stage]
        for rule in stage_rules:
            stage_workdir = join_remote_or_local_path(main_workdir, str(rule["path"]))
            stage_classify_workdir = join_remote_or_local_path(
                main_classify_workdir, str(rule["path"])
            )
            stage_payload = classify_vasp_stage_path(
                stage_classify_workdir,
                task_family=str(rule["task_family"]),
                finish_policy=finish_policy,
                scheduler_jobs=list(campaign.get("scheduler_jobs") or []),
                display_workdir=stage_workdir,
                backend=backend,
                target=target,
                remote_fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
                remote_max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            )
            stages.append(
                build_vasp_stage_record(
                    stage=str(rule["stage"]),
                    workdir=stage_workdir,
                    task_family=str(rule["task_family"]),
                    state=str(stage_payload["state"]),
                    parent_stage=optional_string(rule.get("parent_stage")) or "relax",
                    task_payload=stage_payload,
                    finish_policy=finish_policy,
                )
            )
        for stage in stages:
            summary[stage["state"]] = summary.get(stage["state"], 0) + 1
        tasks.append(
            {
                "name": task.get("name"),
                "workdir": main_workdir,
                "task_family": task.get("task_family"),
                "state": task.get("state"),
                "stages": stages,
            }
        )
    return {
        "status": "ok",
        "backend": campaign.get("backend", "local"),
        "target": campaign.get("target"),
        "project_root": campaign.get("project_root") or campaign.get("source_project_root"),
        "manifest_path": campaign.get("manifest_path") or campaign.get("source_manifest_path"),
        "stage_rules": stage_rules,
        "summary": summary,
        "tasks": tasks,
        "scheduler_jobs": campaign.get("scheduler_jobs", []),
        "can_promote_to_success": False,
    }


def normalize_vasp_stage_rules(
    raw_rules: object, *, include_defaults: bool = False
) -> list[JsonDict]:
    if isinstance(raw_rules, list) and raw_rules:
        rules = []
        for raw in raw_rules:
            if not isinstance(raw, dict):
                continue
            stage = str(raw.get("stage") or raw.get("name") or "").strip()
            if not stage:
                continue
            rules.append(
                {
                    "stage": stage,
                    "path": str(raw.get("path") or stage),
                    "task_family": normalize_task_family(str(raw.get("task_family") or stage)),
                    "parent_stage": optional_string(raw.get("parent_stage")),
                }
            )
        return rules
    if not include_defaults:
        return []
    return [
        {"stage": "static", "path": "static", "task_family": "static", "parent_stage": "relax"},
        {"stage": "dos", "path": "dos", "task_family": "dos_band", "parent_stage": "static"},
        {"stage": "bader", "path": "bader", "task_family": "charge_post", "parent_stage": "static"},
        {"stage": "phonon", "path": "phonon", "task_family": "phonon", "parent_stage": "relax"},
    ]


def canonical_main_stage_for_family(family: str) -> str:
    normalized = normalize_task_family(family)
    if normalized in {
        "static",
        "neb",
        "dos_band",
        "phonon",
        "aimd",
        "soc_magnetism",
        "defect",
        "hybrid",
        "elastic_eos",
        "restart",
        "charge_post",
    }:
        return normalized
    return "relax"


def empty_vasp_stage_summary() -> JsonDict:
    return {
        state: 0
        for state in [
            "missing",
            "ready",
            "running",
            "pending",
            "finished",
            "continuable",
            "failed",
            "blocked",
        ]
    }


def classify_vasp_stage_path(
    workdir: str,
    *,
    task_family: str,
    finish_policy: JsonDict,
    scheduler_jobs: list[JsonDict],
    display_workdir: str | None = None,
    backend: str = "local",
    target: str | None = None,
    remote_fixture_mode: str | None = None,
    remote_max_file_bytes: int = 2_000_000,
) -> JsonDict:
    from servers.vasp_campaign_paths import (
        matching_scheduler_job,
        merge_remote_file_metadata_into_task,
        snapshot_remote_single_vasp_workdir,
    )
    from servers.vasp_failures import fatal_vasp_stage_failure
    from servers.vasp_values import is_absolute_remote_path, is_remote_backend

    source_workdir = display_workdir or workdir
    match = matching_scheduler_job(
        {"workdir": source_workdir, "source_workdir": source_workdir}, scheduler_jobs
    )
    scheduler_state = None
    if match:
        state = str(match.get("state") or "").upper()
        if state in {"RUNNING", "R"}:
            scheduler_state = "running"
        elif state in {"PENDING", "PD", "CONFIGURING", "COMPLETING"}:
            scheduler_state = "pending"

    should_snapshot_remote_stage = is_remote_backend(backend) and (
        is_absolute_remote_path(source_workdir) or remote_fixture_mode == "local_snapshot"
    )
    if should_snapshot_remote_stage:
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target or normalize_remote_target(None),
            fixture_mode=remote_fixture_mode,
            max_file_bytes=remote_max_file_bytes,
            prefix="chem_compute_vasp_stage_",
        )
        if snapshot.get("status") == "ok":
            local_payload = classify_vasp_stage_path(
                str(snapshot["local_workdir"]),
                task_family=task_family,
                finish_policy=finish_policy,
                scheduler_jobs=scheduler_jobs,
                display_workdir=source_workdir,
                backend="local",
            )
            local_payload["workdir"] = source_workdir
            local_payload["source_workdir"] = source_workdir
            local_payload["snapshot_workdir"] = str(snapshot["local_workdir"])
            remote_files = list(snapshot.get("files") or [])
            remote_file_metadata = {
                str(item.get("name")): dict(item)
                for item in remote_files
                if isinstance(item, dict) and item.get("name")
            }
            local_payload["remote_files"] = remote_files
            merge_remote_file_metadata_into_task(local_payload, remote_files)
            if local_payload.get("state") == "not_started" and vasp_stage_inputs_ready(
                Path(str(snapshot["local_workdir"])),
                task_family,
                remote_file_metadata=remote_file_metadata,
            ):
                local_payload["state"] = "ready"
            local_payload["remote"] = {
                "status": snapshot.get("status"),
                "execution": snapshot.get("execution", {}),
            }
            if scheduler_state and local_payload.get("state") not in {"blocked", "failed"}:
                local_payload["state"] = scheduler_state
                local_payload["scheduler_state"] = scheduler_state
                local_payload["scheduler_job"] = match
            return local_payload
        return {
            "workdir": source_workdir,
            "source_workdir": source_workdir,
            "task_family": task_family,
            "state": scheduler_state or "missing",
            "files": {},
            "scheduler_job": match,
            "scheduler_state": scheduler_state,
            "remote": {
                "status": snapshot.get("status"),
                "execution": snapshot.get("execution", {}),
            },
        }
    path = Path(workdir)
    if not path.exists():
        return {
            "workdir": source_workdir,
            "task_family": task_family,
            "state": scheduler_state or "missing",
            "files": {},
            "scheduler_job": match,
            "scheduler_state": scheduler_state,
        }
    task = classify_vasp_task_dir(path, finish_policy)
    task["task_family"] = task_family
    fatal_failure = fatal_vasp_stage_failure(path)
    if fatal_failure["failure_family"] not in {"unknown", "none"}:
        task["state"] = "blocked" if fatal_failure["severity"] == "BLOCK" else "failed"
    elif scheduler_state:
        task["state"] = scheduler_state
    if task["state"] == "not_started" and vasp_stage_inputs_ready(path, task_family):
        task["state"] = "ready"
    task["workdir"] = source_workdir
    if source_workdir != str(path):
        task["snapshot_workdir"] = str(path)
    task["scheduler_job"] = match
    task["scheduler_state"] = scheduler_state
    return task


def vasp_stage_inputs_ready(
    workdir: Path,
    task_family: str,
    *,
    remote_file_metadata: object | None = None,
) -> bool:
    from servers.vasp_family_checks import vasp_family_result
    from servers.vasp_input_checks import parse_potcar_symbols

    metadata = remote_file_metadata if isinstance(remote_file_metadata, dict) else {}
    if not all(
        vasp_snapshot_input_present(workdir, metadata, name)
        for name in ["INCAR", "POSCAR", "POTCAR", "KPOINTS"]
    ):
        return False
    if not (workdir / "POTCAR").exists():
        poscar_summary = parse_poscar_summary(workdir / "POSCAR")
        potcar_symbols = parse_potcar_symbols(workdir / "POTCAR.symbols")
        if not potcar_symbols["symbols"] or potcar_symbols["symbols"] != poscar_summary["symbols"]:
            return False
    return (
        vasp_family_result(
            workdir,
            task_family,
            "preflight",
            remote_file_metadata=remote_file_metadata,
        )["status"]
        == "ok"
    )


def vasp_snapshot_input_present(workdir: Path, metadata: JsonDict, name: str) -> bool:
    path = workdir / name
    if path.exists() and path.is_file() and path.stat().st_size > 0:
        return True
    item = metadata.get(name)
    return bool(
        isinstance(item, dict)
        and item.get("exists")
        and isinstance(item.get("size"), int)
        and item["size"] > 0
    )


def build_vasp_stage_record(
    *,
    stage: str,
    workdir: str,
    task_family: str,
    state: str,
    parent_stage: str | None,
    task_payload: JsonDict,
    finish_policy: JsonDict,
) -> JsonDict:
    from servers.vasp_failures import fatal_vasp_stage_failure
    from servers.vasp_values import is_absolute_remote_path

    normalized_state = "failed" if state == "failed" else state
    failure = None
    if normalized_state in {"blocked", "failed"}:
        failure = (
            fatal_vasp_stage_failure(Path(workdir))
            if not is_absolute_remote_path(workdir)
            else {"failure_family": "unknown"}
        )
    next_action = next_vasp_stage_action(normalized_state)
    return {
        "stage": stage,
        "workdir": workdir,
        "task_family": normalize_task_family(task_family),
        "state": normalized_state,
        "parent_stage": parent_stage,
        "next_action": next_action,
        "failure": failure,
        "metrics": task_payload.get("metrics", {}),
        "scheduler_state": task_payload.get("scheduler_state"),
        "finish_policy": finish_policy,
    }


def next_vasp_stage_action(state: str) -> str:
    return {
        "missing": "create_inputs",
        "ready": "submit",
        "running": "monitor",
        "pending": "monitor_queue",
        "finished": "advance_downstream",
        "continuable": "prepare_restart",
        "failed": "diagnose_failure",
        "blocked": "manual_or_recovery_review",
    }.get(state, "review")


def classify_vasp_campaign_remote(arguments: JsonDict) -> JsonDict:
    import tempfile

    from servers.vasp_campaign_paths import (
        apply_scheduler_state_to_campaign_tasks,
        merge_remote_file_metadata_into_task,
        remote_squeue_jobs_for_campaign,
        resolve_remote_campaign_task_dirs,
        summarize_vasp_campaign_tasks,
    )
    from servers.vasp_compute_audit import collect_task_dependencies, read_vasp_metadata

    target = normalize_remote_target(optional_string(arguments.get("target")))
    snapshot_parent = Path(tempfile.mkdtemp(prefix="chem_compute_vasp_campaign_")).resolve()
    remote_task_dirs = resolve_remote_campaign_task_dirs(arguments, snapshot_parent, target)
    if optional_string(arguments.get("remote_fixture_mode")) != "local_snapshot" and all(
        not Path(str(remote_workdir)).exists() for remote_workdir in remote_task_dirs
    ):
        result = classify_vasp_campaign_remote_fast(arguments, target, remote_task_dirs)
        result["snapshot_root"] = str(snapshot_parent)
        return result
    task_arguments = dict(arguments)
    task_arguments["task_dirs"] = []
    task_arguments.pop("manifest_path", None)
    task_arguments.pop("project_root", None)
    snapshots: list[JsonDict] = []
    for remote_workdir in remote_task_dirs:
        snapshot_root = snapshot_parent / safe_snapshot_dir_name(remote_path_name(remote_workdir))
        snapshot = vasp_remote_audit.snapshot_remote_vasp_workdir(
            source_workdir=remote_workdir,
            snapshot_root=snapshot_root,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            read_metadata=read_vasp_metadata,
            collect_dependencies=collect_task_dependencies,
            arguments={},
        )
        snapshots.append(snapshot)
        task_arguments["task_dirs"].append(str(snapshot["local_workdir"]))
    result = classify_vasp_campaign_local(task_arguments)
    for task, source_workdir, snapshot in zip(
        result["tasks"], remote_task_dirs, snapshots, strict=False
    ):
        task["source_workdir"] = source_workdir
        task["snapshot_workdir"] = str(snapshot["local_workdir"])
        task["workdir"] = source_workdir
        task["remote_files"] = snapshot.get("files", [])
        merge_remote_file_metadata_into_task(task, snapshot.get("files", []))
    scheduler_jobs = remote_squeue_jobs_for_campaign(arguments, target)
    if scheduler_jobs:
        apply_scheduler_state_to_campaign_tasks(
            result["tasks"],
            scheduler_jobs,
            add_scheduler_only_tasks=bool(arguments.get("include_scheduler_state")),
        )
        result["summary"] = summarize_vasp_campaign_tasks(result["tasks"])
    result["backend"] = "remote"
    result["target"] = target
    result["source_manifest_path"] = optional_string(arguments.get("manifest_path"))
    result["source_project_root"] = optional_string(arguments.get("project_root"))
    result["snapshot_root"] = str(snapshot_parent)
    result["scheduler_jobs"] = scheduler_jobs
    return result


def classify_vasp_campaign_remote_fast(
    arguments: JsonDict, target: str, remote_task_dirs: list[str]
) -> JsonDict:
    from servers.vasp_campaign_paths import (
        apply_scheduler_state_to_campaign_tasks,
        remote_squeue_jobs_for_campaign,
        summarize_vasp_campaign_tasks,
    )
    from servers.vasp_campaign_snapshot import fetch_remote_campaign_task_summaries

    finish_policy = dict(arguments.get("finish_policy") or {})
    tasks = fetch_remote_campaign_task_summaries(
        target,
        remote_task_dirs,
        int(arguments.get("scheduler_timeout_seconds") or 30),
        finish_policy,
    )
    scheduler_jobs = remote_squeue_jobs_for_campaign(arguments, target)
    if scheduler_jobs:
        apply_scheduler_state_to_campaign_tasks(
            tasks,
            scheduler_jobs,
            add_scheduler_only_tasks=bool(arguments.get("include_scheduler_state")),
        )
    return {
        "status": "ok",
        "backend": "remote",
        "target": target,
        "source_manifest_path": optional_string(arguments.get("manifest_path")),
        "source_project_root": optional_string(arguments.get("project_root")),
        "summary": summarize_vasp_campaign_tasks(tasks),
        "tasks": tasks,
        "finish_policy": finish_policy,
        "scheduler_jobs": scheduler_jobs,
        "remote_summary_mode": "batch_tail",
    }


def classify_vasp_task_dir(workdir: Path, finish_policy: JsonDict) -> JsonDict:
    from servers.vasp_campaign_snapshot import (
        ionic_campaign_output_is_finished,
        read_campaign_outcar_tail,
        static_campaign_output_is_finished,
    )
    from servers.vasp_family_checks import parse_incar, parse_incar_text
    from servers.vasp_incar_profiles import float_or_none
    from servers.vasp_output_routes import parse_max_force
    from servers.vasp_parser_snapshots import vasp_parse_oszicar

    files = {
        name: workdir / name
        for name in [
            "INCAR",
            "POSCAR",
            "POTCAR",
            "KPOINTS",
            "OUTCAR",
            "OSZICAR",
            "CONTCAR",
            "vasp.err",
        ]
    }
    try:
        family_inputs = read_campaign_family_inputs(workdir)
    except ValueError:
        return {
            "name": workdir.name,
            "workdir": str(workdir),
            "task_family": "generic",
            "state": "blocked",
            "files": {},
            "metrics": {},
            "stderr_markers": ["campaign_family_input_failed"],
            "outcar_completed": False,
            "reached_required_accuracy": False,
            "outcar_source": None,
        }
    family = infer_campaign_task_family_from_inputs(
        str(workdir), family_inputs["metadata"], parse_incar_text(family_inputs["incar_text"])
    )
    outcar_source = files["OUTCAR"] if files["OUTCAR"].exists() else workdir / "OUTCAR.tail"
    outcar_text = read_bounded(outcar_source, 2_000_000) if outcar_source.exists() else ""
    oszicar = (
        vasp_parse_oszicar({"path": str(files["OSZICAR"])}) if files["OSZICAR"].exists() else {}
    )
    stderr = (
        parse_vasp_stderr(files["vasp.err"], 200_000)
        if files["vasp.err"].exists()
        else {"markers": []}
    )
    outcar_tail = read_campaign_outcar_tail(outcar_source)
    outcar_summary = summarize_outcar_tail(outcar_tail)
    if family == "static":
        outcar_summary["_static_completion_verified"] = static_campaign_output_is_finished(
            outcar_tail
        )
    else:
        outcar_summary["_ionic_completion_verified"] = ionic_campaign_output_is_finished(
            outcar_tail
        )
    metrics = {
        "energy_toten_ev": parse_toten_energy(outcar_tail),
        "oszicar_last_free_energy_ev": oszicar.get("last_free_energy"),
        "ionic_steps": oszicar.get("ionic_step_count", 0),
        "max_force_ev_per_ang": parse_max_force(outcar_text) if outcar_text else None,
        "ediffg": float_or_none(parse_incar(files["INCAR"]).get("EDIFFG"))
        if files["INCAR"].exists()
        else None,
    }
    state = classify_vasp_task_state(files, outcar_summary, stderr, metrics, family, finish_policy)
    return {
        "name": workdir.name,
        "workdir": str(workdir),
        "task_family": family,
        "state": state,
        "files": {
            name: {
                "exists": path.exists(),
                "size": path.stat().st_size if path.exists() and path.is_file() else None,
            }
            for name, path in files.items()
        },
        "metrics": metrics,
        "stderr_markers": stderr.get("markers", []),
        "outcar_completed": bool(outcar_summary.get("completed")),
        "reached_required_accuracy": bool(outcar_summary.get("reached_required_accuracy")),
        "outcar_source": str(outcar_source) if outcar_source.exists() else None,
    }


def classify_vasp_task_state(
    files: dict[str, Path],
    outcar_summary: JsonDict,
    stderr: JsonDict,
    metrics: JsonDict,
    task_family: str,
    finish_policy: JsonDict,
) -> str:
    _ = finish_policy
    if stderr.get("markers"):
        return "blocked"
    if completed_vasp_task_is_finished(outcar_summary, metrics, task_family):
        return "finished"
    if (
        files["CONTCAR"].exists()
        and files["CONTCAR"].stat().st_size > 0
        and metrics.get("ionic_steps")
    ):
        return "continuable"
    if files["OUTCAR"].exists() or files["OSZICAR"].exists():
        if files["OSZICAR"].exists() and files["OSZICAR"].stat().st_size == 0:
            return "not_started"
        return "running_pending"
    return "not_started"


def completed_vasp_task_is_finished(
    outcar_summary: JsonDict, metrics: JsonDict, task_family: str
) -> bool:
    if (
        not outcar_summary.get("completed")
        or outcar_summary.get("nelm_reached")
        or outcar_summary.get("error_markers")
        or outcar_summary.get("source_unchanged") is False
        or outcar_summary.get("truncated")
    ):
        return False
    family = normalize_task_family(str(task_family or "generic"))
    if family == "static":
        return bool(outcar_summary.get("_static_completion_verified"))
    return bool(
        outcar_summary.get("reached_required_accuracy")
        and outcar_summary.get("_ionic_completion_verified")
    )


def read_campaign_input_text(path: Path) -> str | None:
    """Read one bounded, complete regular input that is stable throughout."""
    limit = (256 if path.name == "INCAR" else 64) * 1024
    try:
        initial = path.stat()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ValueError(f"campaign_family_input_unreadable:{path.name}") from error
    try:
        if not stat.S_ISREG(initial.st_mode) or initial.st_size > limit:
            raise ValueError(f"campaign_family_input_invalid:{path.name}")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(descriptor, "rb") as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
                raise ValueError(f"campaign_family_input_invalid:{path.name}")
            raw = handle.read(limit)
            after = os.fstat(handle.fileno())
        current = path.stat()
    except OSError as error:
        raise ValueError(f"campaign_family_input_unreadable:{path.name}") from error
    identities = [
        (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
        for st in (initial, before, after, current)
    ]
    if len(raw) != before.st_size or any(identity != identities[0] for identity in identities):
        raise ValueError(f"campaign_family_input_changed:{path.name}")
    return raw.decode("utf-8", errors="replace")


def read_campaign_family_inputs(workdir: Path) -> JsonDict:
    """Project complete campaign inputs to just the declarations used for family."""
    metadata = {}
    for name in ("metadata.json", "run_metadata.json"):
        text = read_campaign_input_text(workdir / name)
        if text is None:
            continue
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            data = None
        if isinstance(data, dict):
            metadata = {key: data[key] for key in ("task_family", "stage") if key in data}
        # The first existing candidate wins even when malformed or not an object.
        break
    text = read_campaign_input_text(workdir / "INCAR") or ""
    nsw_lines = []
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].split("!", 1)[0].strip()
        if "=" in line and line.split("=", 1)[0].strip().upper() == "NSW":
            nsw_lines.append(raw_line)
    return {"metadata": metadata, "incar_text": "\n".join(nsw_lines)}


def infer_campaign_task_family(workdir: Path, metadata: JsonDict) -> str:
    from servers.vasp_family_checks import parse_incar

    if optional_string(metadata.get("task_family") or metadata.get("stage")) or (
        infer_campaign_task_family_from_path(str(workdir)) != "generic"
    ):
        return infer_campaign_task_family_from_inputs(str(workdir), metadata, {})
    return infer_campaign_task_family_from_inputs(
        str(workdir), metadata, parse_incar(workdir / "INCAR")
    )


def infer_campaign_task_family_from_inputs(
    workdir: str, metadata: JsonDict, incar: dict[str, str]
) -> str:
    raw = optional_string(metadata.get("task_family") or metadata.get("stage"))
    if raw:
        return normalize_task_family(raw)
    family = infer_campaign_task_family_from_path(workdir)
    if family != "generic":
        return family
    nsw = optional_string(incar.get("NSW"))
    if nsw is not None and re.fullmatch(r"[+-]?0+", nsw):
        return "static"
    return "generic"


def infer_campaign_task_family_from_path(workdir: str) -> str:
    from servers.vasp_values import path_name

    normalized = re.sub(r"[^a-z0-9]+", "_", path_name(workdir).lower()).strip("_")
    tokens = {token for token in normalized.split("_") if token}
    if normalized in {"static", "sp", "single_point"} or "static" in tokens:
        return "static"
    if normalized in {"relax", "opt", "optimization"} or "relax" in tokens:
        return "relax"
    return "generic"
