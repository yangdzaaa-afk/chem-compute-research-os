"""Snapshot comparison and candidate event reduction without remote execution."""
from __future__ import annotations

import contextlib
import hashlib
import re
import uuid
from pathlib import PurePosixPath

from chem_compute_vasp.fixture_replay import IONIC_SUMMARY_PATTERN, SCF_STEP_PATTERN
from chem_compute_vasp.force_metrics import parse_force_metrics
from chem_compute_vasp.text_output import detect_nelm_reached
from chem_compute_vasp.walltime_monitor import (
    WALLTIME_RULE_ID,
    WALLTIME_RULE_VERSION,
    assess_walltime_budget,
    parse_slurm_duration,
)
from chem_mcp_shared import JsonDict
from project_monitor_values import (
    FAILED_TERMINAL_STATES,
    TERMINAL_STATES,
    _json_bytes,
    _state_name,
    _utc_now,
)


def _vasp_scientific_progress(snapshot: JsonDict, settings: JsonDict) -> list[JsonDict]:
    progress = snapshot.get("progress") or []
    jobs = (snapshot.get("jobs") or {}).get("lookup_by_job") or {}
    summaries = []
    for job_id in settings["job_ids"]:
        job = jobs.get(job_id) or {}
        workdir = job.get("WorkDir")
        if not workdir:
            continue
        matches = [
            item
            for item in progress
            if isinstance(item, dict)
            and item.get("workdir") == workdir
            and item.get("resolved_workdir") == workdir
            and item.get("path_status") == "observed"
        ]
        if len(matches) == 1:
            summaries.append(_vasp_progress_row(job_id, job, matches[0], settings))
    return summaries


def _vasp_progress_row(job_id: str, job: JsonDict, item: JsonDict, settings: JsonDict) -> JsonDict:
    files = item.get("files") or {}
    mismatched_files = {
        name for name, details in files.items()
        if details.get("resolved_path")
        and details["resolved_path"] != str(PurePosixPath(item["workdir"]) / name)
    }
    files = {name: details for name, details in files.items() if name not in mismatched_files}
    outcar = "" if "OUTCAR" in mismatched_files else str(item.get("outcar_tail") or "")
    oszicar = "" if "OSZICAR" in mismatched_files else str(item.get("oszicar_tail") or "")
    ionic = [int(float(match[1])) for match in IONIC_SUMMARY_PATTERN.finditer(oszicar)]
    scf = list(SCF_STEP_PATTERN.finditer(oszicar))
    outcar_iteration = "" if "OUTCAR" in mismatched_files else str(item.get("latest_outcar_iteration") or outcar)
    iterations = re.findall(r"\bIteration\s+(\d+)\(\s*(\d+)\s*\)", outcar_iteration)
    electronic_step = int(scf[-1][2]) if scf else None
    if iterations:
        ionic_index, electronic_index = map(int, iterations[-1])
        ionic.append(max(0, ionic_index - 1))
        if electronic_step is None:
            electronic_step = electronic_index
    outcar_header = "" if "OUTCAR" in mismatched_files else str(item.get("outcar_nelm") or outcar)
    nelm = re.search(r"\bNELM\s*=\s*(\d+)", outcar_header)
    scf_cap = int(nelm[1]) if nelm else None
    force = None
    with contextlib.suppress(ValueError):
        force = parse_force_metrics(outcar)["max_force_ev_per_ang"]
    log_timestamps = [
        files.get(name, {}).get("mtime_epoch_seconds") for name in ("OUTCAR", "OSZICAR", "vasp.err")
    ]
    checkpoint = files.get("CONTCAR") or {}
    checkpoint_bytes = checkpoint.get("size")
    checkpoint_present = None
    if type(checkpoint_bytes) is int:
        checkpoint_present = checkpoint_bytes > 0
    elif checkpoint.get("exists") is False:
        checkpoint_present = False
    scheduler_state = _state_name(job)
    walltime_risk = "unknown"
    if scheduler_state == "RUNNING" and "OUTCAR" not in mismatched_files:
        walltime_risk = assess_walltime_budget(
            {**job, "JobState": scheduler_state},
            str(item.get("latest_outcar_loop") or outcar),
            minimum_electronic_loops=settings.get("walltime_minimum_loops", 10),
        )["status"]
    elapsed = parse_slurm_duration(job.get("RunTime"))
    limit = parse_slurm_duration(job.get("TimeLimit"))
    return {
        "job_id": job_id,
        "workdir": item["workdir"],
        "scheduler_state": scheduler_state,
        "allocation_epoch": job.get("allocation_epoch") or job.get("StartTime"),
        "electronic_step": electronic_step,
        "ionic_steps_completed": max(ionic, default=None),
        "max_force_ev_per_ang": force,
        "scf_cap_reached": True if detect_nelm_reached(outcar) else (
            electronic_step >= scf_cap if electronic_step is not None and scf_cap is not None else None
        ),
        "last_output_mtime_epoch_seconds": max(
            (value for value in log_timestamps if type(value) is int), default=None
        ),
        "checkpoint_present": checkpoint_present,
        "checkpoint_mtime_epoch_seconds": checkpoint.get("mtime_epoch_seconds") if checkpoint_present else None,
        "remaining_walltime_seconds": max(0, limit - elapsed) if limit is not None and elapsed is not None else None,
        "walltime_risk": walltime_risk,
    }


def _snapshot_summary(snapshot: JsonDict) -> JsonDict:
    job_observations = snapshot.get("jobs") if isinstance(snapshot.get("jobs"), dict) else {}
    lookup = job_observations.get("lookup_by_job") if isinstance(job_observations, dict) else {}
    progress = snapshot.get("progress") if isinstance(snapshot.get("progress"), list) else []
    return {
        "snapshot_id": snapshot.get("snapshot_id"),
        "status": snapshot.get("status"),
        "target": snapshot.get("target"),
        "observed_at": snapshot.get("observed_at"),
        "queue": snapshot.get("queue"),
        "job_states": {
            str(job_id): _state_name(record) or None
            for job_id, record in (lookup or {}).items()
        },
        "progress": [
            {
                "workdir": item.get("workdir"),
                "resolved_workdir": item.get("resolved_workdir"),
                "path_status": item.get("path_status"),
                "files": {
                    name: meta.get("size")
                    for name, meta in (item.get("files") or {}).items()
                    if isinstance(meta, dict)
                },
            }
            for item in progress
            if isinstance(item, dict)
        ],
        "warning_classes": snapshot.get("warning_classes") or [],
        "fatal_markers": snapshot.get("fatal_markers") or [],
        "scientific_classification": snapshot.get("scientific_classification"),
        "scientific_progress": snapshot.get("scientific_progress") or [],
        "transport_status": (snapshot.get("transport_receipt") or {}).get("status"),
        "snapshot_error": snapshot.get("error"),
        "source_failures": [
            {
                "source_id": source.get("source_id"),
                "failure_class": (source.get("error") or {}).get("failure_class"),
            }
            for source in snapshot.get("sources") or []
            if source.get("status") == "failed"
        ],
        "can_promote_to_success": False,
    }


def _progress_marker(item: JsonDict) -> str:
    files = item.get("files") if isinstance(item.get("files"), dict) else {}
    checkpoint = files.get("CONTCAR") or {}
    payload = {
        "files": {
            name: meta.get("size")
            for name, meta in sorted(files.items())
            if isinstance(meta, dict) and name in {"OUTCAR", "OSZICAR", "vasp.err"}
        },
        "tails": {
            field: hashlib.sha256(str(item.get(field) or "").encode("utf-8")).hexdigest()
            for field in ("outcar_tail", "oszicar_tail", "vasp_err_tail")
        },
    }
    if (checkpoint.get("size") or 0) > 0:
        payload["checkpoint"] = {
            "size": checkpoint["size"],
            "mtime_epoch_seconds": checkpoint.get("mtime_epoch_seconds"),
        }
    return hashlib.sha256(_json_bytes(payload)).hexdigest()


def _progress_events(state, snapshot, summary, add):
    previous_progress = {
        item["job_id"]: item for item in (state.get("last_summary") or {}).get("scientific_progress", [])
    }
    for job_id, convergence in (snapshot.get("scientific_convergence") or {}).items():
        if convergence.get("status") == "converged":
            add("scientific_converged", "info", f"{job_id}:{convergence.get('allocation_epoch')}", {
                "job_id": job_id, "allocation_epoch": convergence.get("allocation_epoch"),
                "qualification": convergence,
            })
    diagnosis_counts = state.setdefault("first_scf_observations", {})
    previous_counts = dict(diagnosis_counts)
    diagnosis_counts.clear()
    for progress in summary["scientific_progress"]:
        job = progress["job_id"]
        if progress["scheduler_state"] != "RUNNING":
            continue
        previous = previous_progress.get(job) or {}
        same_allocation = progress["allocation_epoch"] == previous.get("allocation_epoch")
        checkpoint = progress["checkpoint_mtime_epoch_seconds"]
        last_checkpoint = previous.get("checkpoint_mtime_epoch_seconds")
        if same_allocation and type(checkpoint) is int and (
            (type(last_checkpoint) is int and checkpoint > last_checkpoint)
            or previous.get("checkpoint_present") is False
        ):
            add("checkpoint_updated", "info", f"{job}:{progress['allocation_epoch']}:{checkpoint}", progress)
        if (
            progress["electronic_step"] is None or progress["ionic_steps_completed"] != 0
            or progress["checkpoint_present"] is not False
        ):
            continue
        count = previous_counts.get(job, 0) + 1 if same_allocation else 1
        diagnosis_counts[job] = count
        if count >= state["settings"]["stall_after"] and (
            progress["electronic_step"] != previous.get("electronic_step")
            or progress["last_output_mtime_epoch_seconds"] != previous.get("last_output_mtime_epoch_seconds")
        ):
            add(
                "scientific_progress_needs_diagnosis", "warning", f"{job}:{progress['allocation_epoch']}",
                {**progress, "reason": "output_advances_without_ionic_step_or_checkpoint",
                 "consecutive_observations": count},
            )


def _source_failure_events(state, snapshot, summary, add):
    status = str(snapshot.get("status") or "unknown")
    if status in {"failed", "partial", "blocked"}:
        source_failures = summary["source_failures"]
        failure_classes = [
            str(item.get("failure_class") or "") for item in source_failures
        ]
        snapshot_error = summary.get("snapshot_error")
        if isinstance(snapshot_error, dict):
            failure_classes.append(str(snapshot_error.get("failure_class") or ""))
        failure_text = " ".join(failure_classes).lower()
        transport = str(summary.get("transport_status") or "").lower()
        if status == "blocked":
            add("monitor_blocked", "error", "blocked", {"snapshot_status": status, "source_failures": source_failures})
        elif any(word in failure_text for word in ("permission", "denied", "auth")):
            add("permission_denied", "error", "permission_denied", {"source_failures": source_failures})
        elif int(state.get("consecutive_observation_failures") or 0) >= 3:
            failure_class = str(
                next((item for item in failure_classes if item), None)
                or "monitor_observation_failed"
            )
            unreachable = transport == "failed" or any(
                word in failure_text for word in ("connection", "timeout", "unreachable", "ssh")
            )
            event_type = "remote_unreachable" if unreachable else "monitor_observation_failed"
            add(event_type, "error", failure_class, {"source_failures": source_failures, "failure_class": failure_class})

    queue = summary.get("queue") if isinstance(summary.get("queue"), dict) else {}
    query = queue.get("query") if isinstance(queue.get("query"), dict) else {}
    if int(query.get("raw_match_count") or 0) > 0 and int(query.get("parsed_job_count") or 0) == 0:
        add("parse_empty", "error", "queue_parse_empty", {"queue_query": query, "parse_failures": queue.get("parse_failures") or []})
    return queue, status


def _scheduler_events(state, snapshot, summary, queue, status, add):
    jobs = snapshot.get("jobs") if isinstance(snapshot.get("jobs"), dict) else {}
    lookup = jobs.get("lookup_by_job") if isinstance(jobs.get("lookup_by_job"), dict) else {}
    missing_counts = state.setdefault("job_miss_counts", {})
    queue_by_job = {
        str(row.get("job_id")): row
        for row in queue.get("jobs") or []
        if isinstance(row, dict) and _state_name(row)
    }
    terminal_workdirs: set[str] = set()
    active_workdirs: set[str] = set()
    for record in [*queue_by_job.values(), *lookup.values()]:
        if not isinstance(record, dict):
            continue
        workdir = str(record.get("WorkDir") or record.get("workdir") or "")
        if workdir and (scheduler_state := _state_name(record)):
            if scheduler_state in TERMINAL_STATES:
                terminal_workdirs.add(workdir)
            else:
                active_workdirs.add(workdir)
    ended_workdirs = terminal_workdirs - active_workdirs
    previous_job_states = (state.get("last_summary") or {}).get("job_states") or {}
    for job_id in state["settings"]["job_ids"]:
        record = lookup.get(job_id)
        scheduler_state = _state_name(record)
        if scheduler_state in TERMINAL_STATES:
            missing_counts.pop(job_id, None)
            if (
                isinstance(record, dict)
                and record.get("detail_source") == "sacct"
                and (state.get("terminal_jobs") or {}).get(job_id) == scheduler_state
            ):
                continue
            event_type = "terminal"
            severity = "error" if scheduler_state in FAILED_TERMINAL_STATES else "info"
            restart_identity = (
                str(record.get("allocation_epoch") or "")
                or "|".join(
                    str(record.get(field) or "")
                    for field in ("SubmitTime", "StartTime", "Restarts", "RestartCnt")
                )
            ) if isinstance(record, dict) else ""
            add(
                event_type,
                severity,
                f"{job_id}:{scheduler_state}:{restart_identity}",
                {
                    "job_id": job_id,
                    "scheduler_state": scheduler_state,
                    "allocation_epoch": (record.get("allocation_epoch") or record.get("StartTime")) if isinstance(record, dict) else None,
                    "exit_code": record.get("ExitCode") if isinstance(record, dict) else None,
                    "scientific_success": False,
                    "scientific_converged": (snapshot.get("scientific_convergence") or {}).get(job_id, {}).get("status") == "converged",
                },
            )
        elif record is None:
            errors = jobs.get("errors_by_job") if isinstance(jobs.get("errors_by_job"), dict) else {}
            failure = (errors.get(job_id) or {}).get("failure_class")
            if (
                state["settings"].get("monitor_kind", "vasp") == "vasp"
                and (
                    job_id in queue_by_job
                    or failure in {"monitor_source_missing", "monitor_jobs_projection_failed"}
                )
            ) or (
                failure == "scheduler_job_not_found" and status != "completed"
            ):
                missing_counts.pop(job_id, None)
            elif failure == "scheduler_job_not_found":
                missing_counts[job_id] = int(missing_counts.get(job_id) or 0) + 1
                if missing_counts[job_id] >= 3:
                    add("scheduler_mismatch", "error", f"{job_id}:{failure}", {"job_id": job_id, "failure_class": failure, "consecutive_missing_observations": missing_counts[job_id]})
            elif failure and any(
                word in str(failure).lower()
                for word in ("permission", "denied", "auth", "connection", "timeout", "unreachable", "ssh")
            ):
                failure_text = str(failure).lower()
                if any(word in failure_text for word in ("permission", "denied", "auth")):
                    add("permission_denied", "error", f"{job_id}:{failure}", {"job_id": job_id, "failure_class": failure})
                elif int(state.get("consecutive_observation_failures") or 0) >= 3:
                    add("remote_unreachable", "error", f"{job_id}:{failure}", {"job_id": job_id, "failure_class": failure})
            elif failure:
                add("scheduler_mismatch", "error", f"{job_id}:{failure}", {"job_id": job_id, "failure_class": failure})
        else:
            missing_counts.pop(job_id, None)
            previous_scheduler_state = previous_job_states.get(job_id)
            if scheduler_state and previous_scheduler_state and scheduler_state != previous_scheduler_state:
                allocation = record.get("allocation_epoch") or record.get("StartTime") or ""
                add(
                    "scheduler_state_changed", "info",
                    f"{job_id}:{allocation}:{previous_scheduler_state}:{scheduler_state}",
                    {"job_id": job_id, "previous_scheduler_state": previous_scheduler_state,
                     "scheduler_state": scheduler_state},
                )
            errors = jobs.get("errors_by_job") if isinstance(jobs.get("errors_by_job"), dict) else {}
            failure = (errors.get(job_id) or {}).get("failure_class")
            if failure:
                add(
                    "scheduler_mismatch",
                    "error",
                    f"{job_id}:{failure}",
                    {"job_id": job_id, "failure_class": failure},
                )
    return ended_workdirs


def _fatal_and_walltime_events(state, summary, ended_workdirs, add):
    fatal_markers = summary.get("fatal_markers") or []
    for marker in fatal_markers:
        name = str(marker.get("marker") or "unknown")
        refs = sorted(str(value) for value in marker.get("source_refs") or [])
        eligible_refs = [
            ref
            for ref in refs
            if not any(
                ref.startswith((f"log:{workdir}/", f"parser_file:{workdir}/", f"image_file:{workdir}/", f"progress:{workdir}:"))
                for workdir in ended_workdirs
            )
        ]
        for source_ref in eligible_refs if refs else [""]:
            add("abnormal", "error", f"{source_ref}:{name}", {"marker": name, "source_ref": source_ref, "samples": marker.get("samples") or []})

    for warning in summary.get("warning_classes") or []:
        if warning.get("warning_class") != "WALLTIME_BUDGET_RISK":
            continue
        source_refs = [str(item) for item in warning.get("source_refs") or ["unknown"]]
        add(
            "walltime_budget_risk",
            "warning",
            "|".join(source_refs),
            {
                "warning_class": "WALLTIME_BUDGET_RISK",
                "rule_id": WALLTIME_RULE_ID,
                "rule_version": WALLTIME_RULE_VERSION,
                "source_refs": source_refs,
                "samples": warning.get("samples") or [],
                "minimum_electronic_loops": state["settings"].get(
                    "walltime_minimum_loops", 10
                ),
                "automatic_remote_action": "none",
            },
        )


def _identity_events(state, snapshot, add):
    science = snapshot.get("scientific_classification")
    if isinstance(science, dict):
        trigger = science.get("trigger")
        if (state.get("scientific_monitoring") or {}).get("confirmed_episode_id") == science.get("episode_id") and science.get("episode_id"):
            trigger = "persistent_criterion_violation"
        event_type = {
            "suspect": "scientific_identity_suspect",
            "persistent_criterion_violation": "scientific_identity_violation_persistent",
            "evidence_unavailable": "scientific_monitor_unavailable",
        }.get(str(trigger))
        if event_type:
            key = "|".join(
                str(value or "")
                for value in (
                    science.get("profile_sha256"),
                    science.get("episode_id"),
                    trigger,
                    science.get("blocker"),
                )
            )
            add(
                event_type,
                "error",
                key,
                {
                    "profile_id": science.get("profile_id"),
                    "profile_version": science.get("profile_version"),
                    "workdir": science.get("workdir"),
                    "classification": science.get("status"),
                    "blocker": science.get("blocker"),
                    "trigger": trigger,
                    "episode_id": science.get("episode_id"),
                    "contcar_sha256": science.get("contcar_sha256"),
                    "violated_bonds": science.get("violated_bonds") or [],
                    "species_graph": science.get("species_graph"),
                    "confirmation_observations": science.get(
                        "violation_consecutive_observations"
                    ),
                    "required_confirmation_observations": science.get(
                        "confirm_observations"
                    ),
                    "automatic_remote_action": "none",
                },
            )


def _stall_events(state, snapshot, snapshot_sha256, observed_at, ended_workdirs, add):
    monitor_id = str(state["monitor_id"])
    from chem_compute_core.monitor_trend import (
        ObservationSample,
        SnapshotHistoryWindow,
        StallSeverity,
        append_observation,
        evaluate_stall,
    )

    histories = state.setdefault("trend_history", {})
    # A progress directory can exist before Slurm allocates the job.  Missing
    # output during PENDING/DEPENDENCY is expected queue behavior, so the
    # generic stall window is valid only after scheduler identity confirms an
    # active RUNNING allocation.  Keep this separate from the scientific
    # progress classifier, which handles the first SCF phase.
    scheduler_by_workdir = {}
    jobs = snapshot.get("jobs") if isinstance(snapshot.get("jobs"), dict) else {}
    records = [
        *(jobs.get("lookup_by_job") or {}).values(),
        *((snapshot.get("queue") or {}).get("jobs") or []),
    ]
    for record in records:
        if not isinstance(record, dict):
            continue
        record_workdir = str(record.get("WorkDir") or record.get("workdir") or "")
        scheduler_state = _state_name(record)
        if record_workdir and scheduler_state:
            scheduler_by_workdir[record_workdir] = scheduler_state
    for progress in snapshot.get("progress") or []:
        if not isinstance(progress, dict):
            continue
        workdir = str(progress.get("workdir") or "")
        if not workdir:
            continue
        scheduler_state = scheduler_by_workdir.get(workdir)
        if scheduler_state != "RUNNING":
            # Clear samples accumulated before allocation (or after terminal
            # state) so a later RUNNING allocation starts with a fresh window.
            histories.pop(workdir, None)
            continue
        progress_error = progress.get("error") if isinstance(progress.get("error"), dict) else {}
        if progress_error.get("failure_class") == "progress_scope_ambiguous":
            add(
                "progress_scope_ambiguous",
                "warning",
                f"{workdir}:candidate-set",
                {
                    "workdir": workdir,
                    "candidate_workdirs": progress.get("candidate_workdirs") or [],
                    "reason": "multiple_nested_candidates_require_explicit_workdirs",
                },
            )
            continue
        if progress.get("path_status") != "observed":
            continue
        resolved_workdir = str(progress.get("resolved_workdir") or workdir)
        if workdir in ended_workdirs or resolved_workdir in ended_workdirs:
            histories.pop(workdir, None)
            continue
        relative_parts = None
        try:
            relative = PurePosixPath(resolved_workdir).relative_to(
                PurePosixPath(workdir)
            )
            relative_parts = relative.parts
        except ValueError:
            pass
        if relative_parts is None or len(relative_parts) > 1:
            add(
                "progress_scope_ambiguous",
                "warning",
                f"{workdir}:{resolved_workdir}",
                {
                    "workdir": workdir,
                    "resolved_workdir": resolved_workdir,
                    "reason": "nested_candidate_scope_requires_explicit_workdirs",
                },
            )
            continue
        outcar_tail = str(progress.get("outcar_tail") or "")
        if "General timing and accounting informations for this job" in outcar_tail:
            continue
        marker = _progress_marker(progress)
        previous = histories.get(workdir) or []
        window = SnapshotHistoryWindow(
            campaign_id=monitor_id,
            task_key=workdir,
            max_samples=128,
            samples=tuple(
                ObservationSample.model_validate(item)
                for item in previous[-127:]
            ),
        )
        window = append_observation(
            window,
            ObservationSample(
                observed_at=observed_at,
                observation_sha256=snapshot_sha256,
                progress_marker=marker,
            ),
        )
        histories[workdir] = [sample.model_dump(mode="json") for sample in window.samples]
        decision = evaluate_stall(window, threshold=int(state["settings"]["stall_after"]))
        if decision.severity == StallSeverity.STALLED:
            add(
                "stalled",
                "warning",
                f"{workdir}:{marker}",
                {
                    "workdir": workdir,
                    "unchanged_progress_count": decision.unchanged_progress_count,
                    "threshold": decision.threshold,
                    "evidence_sha256": decision.evidence_sha256,
                },
            )


def _candidate_events(state: JsonDict, snapshot: JsonDict, snapshot_sha256: str) -> list[JsonDict]:
    monitor_id = str(state["monitor_id"])
    observed_at = str(snapshot.get("observed_at") or _utc_now())
    summary = _snapshot_summary(snapshot)
    candidates: list[JsonDict] = []

    def add(event_type: str, severity: str, key: str, details: JsonDict) -> None:
        dedupe_key = hashlib.sha256(f"{monitor_id}|{event_type}|{key}".encode()).hexdigest()
        candidates.append(
            {
                "event_id": uuid.uuid4().hex,
                "monitor_id": monitor_id,
                "event_type": event_type,
                "severity": severity,
                "observed_at": observed_at,
                "dedupe_key": dedupe_key,
                "snapshot_sha256": snapshot_sha256,
                "snapshot_path": "latest_snapshot.json",
                "details": details,
                "handled": False,
            }
        )
    _progress_events(state, snapshot, summary, add)
    queue, status = _source_failure_events(state, snapshot, summary, add)
    ended_workdirs = _scheduler_events(state, snapshot, summary, queue, status, add)
    _fatal_and_walltime_events(state, summary, ended_workdirs, add)
    _identity_events(state, snapshot, add)
    _stall_events(state, snapshot, snapshot_sha256, observed_at, ended_workdirs, add)
    return candidates
