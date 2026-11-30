"""Real-run scheduler and progress observations and log previews."""
from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import REMOTE_PROJECT_ROOT, JsonDict, remote_project_root_for_target
from mcp_execution_ports import run_remote_process as run_remote_process
from mcp_lifecycle_values import (
    lifecycle_boundary_fields,
    lifecycle_planned_response,
    lifecycle_result_response,
    lifecycle_skip,
    lifecycle_target_tool,
    merge_lifecycle_arguments,
)
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import normalize_engine_name as normalize_engine_name
from mcp_remote_admission import validate_remote_authorization as validate_remote_authorization
from mcp_router_call import lifecycle_delegate_tool
from quantum_failure_diagnosis import quantum_failure_diagnosis
from quantum_job_status import scheduler_observation


def lifecycle_status_call_has_evidence(call: JsonDict) -> bool:
    if call.get("status") == "SKIP":
        return False
    if call.get("call_status") != "ok":
        return False
    result = call.get("result")
    if not isinstance(result, dict):
        return False
    return result.get("status") in {"ok", "partial_ok"}


def lifecycle_status_call_failure_blockers(call: JsonDict, *, role: str) -> list[str]:
    if call.get("status") == "SKIP":
        return []
    result = call.get("result") if isinstance(call.get("result"), dict) else {}
    result_status = str(call.get("result_status") or result.get("status") or "").lower()
    failed = call.get("call_status") not in {None, "ok"} or result_status in {
        "block",
        "blocked",
        "error",
        "failed",
        "rejected",
    }
    if not failed:
        return []
    blockers = [f"{role}_tool_failed"]
    error = call.get("error") if isinstance(call.get("error"), dict) else {}
    error_code = str(error.get("code") or "")
    if error_code:
        blockers.append(f"{role}_tool_{error_code}")
    if error_code == "handler_exception":
        blockers.append("target_tool_exception")
    result_blockers = result.get("blockers")
    if isinstance(result_blockers, list):
        blockers.extend(str(blocker) for blocker in result_blockers)
    return list(dict.fromkeys(blockers))


def lifecycle_monitoring_evidence_summary(*, scheduler: JsonDict, progress: JsonDict) -> JsonDict:
    scheduler_has_evidence = lifecycle_status_call_has_evidence(scheduler)
    progress_has_evidence = lifecycle_status_call_has_evidence(progress)
    failure_blockers = [
        *lifecycle_status_call_failure_blockers(scheduler, role="scheduler"),
        *lifecycle_status_call_failure_blockers(progress, role="engine_progress"),
    ]
    blockers: list[str] = []
    if not scheduler_has_evidence:
        blockers.append("scheduler_evidence_missing")
    if not progress_has_evidence:
        blockers.append("engine_progress_evidence_missing")
    blockers = list(dict.fromkeys([*blockers, *failure_blockers]))
    if failure_blockers or (not scheduler_has_evidence and not progress_has_evidence):
        status = "BLOCK"
        monitoring_status = "BLOCK"
    elif blockers:
        status = "REVIEW"
        monitoring_status = "REVIEW"
    else:
        status = "ok"
        monitoring_status = "PASS"
    return {
        "status": status,
        "monitoring_evidence_status": monitoring_status,
        "status_evidence_complete": not blockers,
        "status_evidence_blockers": blockers,
        "scheduler_evidence_observed": scheduler_has_evidence,
        "engine_progress_evidence_observed": progress_has_evidence,
        "status_evidence_required": [
            "scheduler evidence",
            "engine progress or bounded log/file evidence",
        ],
    }


def lifecycle_status_call_requires_remote_authorization(
    *,
    tool: str,
    arguments: JsonDict,
) -> bool:
    if arguments.get("fixture_stdout") is not None:
        return False
    if str(arguments.get("backend") or "remote").lower() == "local":
        return False
    return tool in {
        "remote_job_detail",
        "remote_vasp_progress",
        "remote_vasp_monitor_snapshot",
        "remote_gaussian_status",
        "remote_gaussian_progress",
    }


def lifecycle_status_authorization_block(
    *,
    engine: str,
    arguments: JsonDict,
    scheduler_target_tool: JsonDict,
    progress_target_tool: JsonDict,
) -> JsonDict | None:
    ticket_path_value = optional_string(arguments.get("authorization_ticket_path"))
    if ticket_path_value:
        ticket_path = Path(ticket_path_value).expanduser()
        if not ticket_path.exists() or not ticket_path.is_file():
            return lifecycle_planned_response(
                engine=engine,
                action="status",
                target_tool=scheduler_target_tool,
                status="BLOCK",
                extra={
                    "progress_target_tool": progress_target_tool,
                    "blockers": ["authorization_ticket_path_missing"],
                    "authorization_ticket_path": str(ticket_path),
                    "authorization_required": True,
                    "status_execution_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "remote_status_read_executed": False,
                    "claim_release_performed": False,
                },
            )
        authorization = validate_remote_authorization(arguments, action=f"{engine}_status_read")
        if authorization.get("status") != "authorized":
            return lifecycle_planned_response(
                engine=engine,
                action="status",
                target_tool=scheduler_target_tool,
                status="BLOCK",
                extra={
                    "progress_target_tool": progress_target_tool,
                    "blockers": ["authorization_ticket_scope_invalid"],
                    "authorization": authorization,
                    "authorization_required": True,
                    "status_execution_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "remote_status_read_executed": False,
                    "claim_release_performed": False,
                },
            )
    # Scheduler/progress status is read-only.  Keep malformed explicit ticket
    # paths blocked, but do not make agents manufacture a ticket merely to
    # inspect a job or bounded engine progress.
    return None


def lifecycle_vasp_snapshot_projection_call(
    snapshot_call: JsonDict,
    *,
    tool: str,
    result: JsonDict | None,
) -> JsonDict:
    return {
        "server": "remote-cluster",
        "tool": tool,
        "requested_tool": tool,
        "canonical_tool": tool,
        "projection_source_tool": "remote_vasp_monitor_snapshot",
        "call_status": snapshot_call.get("call_status"),
        "result_status": result.get("status")
        if isinstance(result, dict)
        else snapshot_call.get("result_status"),
        "error": snapshot_call.get("error"),
        "result": result,
    }


def lifecycle_vasp_scheduler_projection(
    snapshot_call: JsonDict,
    *,
    enabled: bool,
    job_ids: list[str],
) -> JsonDict:
    if not enabled or not job_ids:
        return lifecycle_skip(
            "job_ids_missing_or_scheduler_disabled",
            server="remote-cluster",
            tool="remote_job_detail",
        )
    snapshot = snapshot_call.get("result")
    if snapshot_call.get("call_status") != "ok" or not isinstance(snapshot, dict):
        return lifecycle_vasp_snapshot_projection_call(
            snapshot_call,
            tool="remote_job_detail",
            result=None,
        )
    job_observations = snapshot.get("jobs") if isinstance(snapshot.get("jobs"), dict) else {}
    lookup = (
        job_observations.get("lookup_by_job")
        if isinstance(job_observations.get("lookup_by_job"), dict)
        else {}
    )
    errors = (
        job_observations.get("errors_by_job")
        if isinstance(job_observations.get("errors_by_job"), dict)
        else {}
    )
    jobs = [lookup[job_id] for job_id in job_ids if isinstance(lookup.get(job_id), dict)]
    found = [job_id for job_id in job_ids if isinstance(lookup.get(job_id), dict)]
    missing = [job_id for job_id in job_ids if job_id not in set(found)]
    snapshot_status = str(snapshot.get("status") or "").lower()
    status = (
        "failed"
        if snapshot_status in {"failed", "blocked"}
        else "partial_ok"
        if snapshot_status == "partial" or errors
        else "ok"
    )
    return lifecycle_vasp_snapshot_projection_call(
        snapshot_call,
        tool="remote_job_detail",
        result={
            "status": status,
            "snapshot_id": snapshot.get("snapshot_id"),
            "observed_at": snapshot.get("observed_at"),
            "target": snapshot.get("target"),
            "job_ids": job_ids,
            "found_job_ids": found,
            "missing_job_ids": missing,
            "lookup_by_job": lookup,
            "errors_by_job": errors,
            "accounting_by_job": job_observations.get("accounting_by_job") or {},
            "jobs": jobs,
            "queue": snapshot.get("queue") or {},
            "sources": snapshot.get("sources") or [],
            "execution": snapshot.get("transport_receipt"),
            "can_promote_to_success": False,
        },
    )


def lifecycle_vasp_progress_projection(
    snapshot_call: JsonDict,
    *,
    enabled: bool,
    workdirs: list[str],
) -> JsonDict:
    if not enabled or not workdirs:
        return lifecycle_skip(
            "workdirs_missing_or_progress_disabled",
            server="remote-cluster",
            tool="remote_vasp_progress",
        )
    snapshot = snapshot_call.get("result")
    if snapshot_call.get("call_status") != "ok" or not isinstance(snapshot, dict):
        return lifecycle_vasp_snapshot_projection_call(
            snapshot_call,
            tool="remote_vasp_progress",
            result=None,
        )
    tasks = snapshot.get("progress") if isinstance(snapshot.get("progress"), list) else []
    snapshot_status = str(snapshot.get("status") or "").lower()
    status = (
        "failed"
        if snapshot_status in {"failed", "blocked"}
        else "partial_ok"
        if snapshot_status == "partial"
        else "ok"
    )
    return lifecycle_vasp_snapshot_projection_call(
        snapshot_call,
        tool="remote_vasp_progress",
        result={
            "status": status,
            "snapshot_id": snapshot.get("snapshot_id"),
            "backend": "remote",
            "target": snapshot.get("target"),
            "tasks": tasks,
            "execution": snapshot.get("transport_receipt"),
            "can_promote_to_success": False,
        },
    )


def chem_compute_real_run_status(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    target = optional_string(arguments.get("target"))
    job_ids = [str(job_id) for job_id in arguments.get("job_ids") or []]
    workdirs = [str(path) for path in arguments.get("workdirs") or []]
    if not workdirs and optional_string(arguments.get("workdir")):
        workdirs = [str(arguments["workdir"])]
    include_scheduler = arguments.get("include_scheduler", True) is not False
    include_progress = arguments.get("include_progress", True) is not False
    if engine not in {"vasp", "gaussian"}:
        return lifecycle_planned_response(
            engine=engine,
            action="status",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )

    execute = arguments.get("execute") is not False
    scheduler: JsonDict
    progress: JsonDict
    monitor_snapshot: JsonDict | None = None
    if engine == "vasp":
        scheduler_args = merge_lifecycle_arguments(
            {"target": target, "job_ids": job_ids},
            arguments.get("scheduler_arguments"),
            ["target", "job_ids"],
        )
        progress_args = merge_lifecycle_arguments(
            {"target": target, "workdirs": workdirs},
            arguments.get("progress_arguments"),
            ["target", "workdirs"],
        )
        snapshot_args = {
            "job_ids": job_ids if include_scheduler else [],
            "workdirs": workdirs if include_progress else [],
        }
        if optional_string(arguments.get("remote_root")):
            snapshot_args["remote_root"] = optional_string(arguments.get("remote_root"))
        if optional_string(arguments.get("queue_workdir_prefix")):
            snapshot_args["queue_workdir_prefix"] = optional_string(
                arguments.get("queue_workdir_prefix")
            )
        if target is not None:
            snapshot_args["target"] = target
        for key in ("target", "job_ids", "timeout_seconds"):
            if key in scheduler_args and key != "fixture_stdout":
                snapshot_args[key] = scheduler_args[key]
        for key in (
            "target",
            "workdirs",
            "lines",
            "timeout_seconds",
            "queue_workdir_prefix",
        ):
            if key in progress_args and key != "fixture_stdout":
                snapshot_args[key] = progress_args[key]
        if isinstance(arguments.get("snapshot_arguments"), dict):
            snapshot_args.update(arguments["snapshot_arguments"])
        if not include_scheduler:
            snapshot_args["job_ids"] = []
        if not include_progress:
            snapshot_args["workdirs"] = []
        snapshot_target_tool = lifecycle_target_tool(
            "remote-cluster",
            "remote_vasp_monitor_snapshot",
            snapshot_args,
        )
        scheduler_target_tool = lifecycle_target_tool(
            "remote-cluster", "remote_job_detail", scheduler_args
        )
        progress_target_tool = lifecycle_target_tool(
            "remote-cluster", "remote_vasp_progress", progress_args
        )
        if not execute:
            return lifecycle_planned_response(
                engine=engine,
                action="status",
                target_tool=snapshot_target_tool,
                extra={
                    "scheduler_target_tool": scheduler_target_tool,
                    "progress_target_tool": progress_target_tool,
                    "status_execution_required": True,
                },
            )
        if (
            scheduler_args.get("fixture_stdout") is not None
            or progress_args.get("fixture_stdout") is not None
        ) and snapshot_args.get("fixture_stdout") is None:
            return lifecycle_planned_response(
                engine=engine,
                action="status",
                target_tool=snapshot_target_tool,
                status="BLOCK",
                extra={
                    "scheduler_target_tool": scheduler_target_tool,
                    "progress_target_tool": progress_target_tool,
                    "blockers": ["legacy_vasp_fixture_requires_framed_snapshot_fixture"],
                    "remote_status_read_executed": False,
                },
            )
        snapshot_requested = bool(
            (include_scheduler and snapshot_args.get("job_ids"))
            or (include_progress and snapshot_args.get("workdirs"))
            or snapshot_args.get("fixture_stdout") is not None
        )
        status_remote_read_required = snapshot_requested and (
            lifecycle_status_call_requires_remote_authorization(
                tool="remote_vasp_monitor_snapshot",
                arguments=snapshot_args,
            )
        )
        if status_remote_read_required:
            authorization_block = lifecycle_status_authorization_block(
                engine=engine,
                arguments=arguments,
                scheduler_target_tool=snapshot_target_tool,
                progress_target_tool=progress_target_tool,
            )
            if authorization_block is not None:
                return authorization_block
        monitor_snapshot = (
            lifecycle_delegate_tool(
                server="remote-cluster",
                tool="remote_vasp_monitor_snapshot",
                arguments=snapshot_args,
            )
            if snapshot_requested
            else lifecycle_skip(
                "job_ids_and_workdirs_missing_or_monitoring_disabled",
                server="remote-cluster",
                tool="remote_vasp_monitor_snapshot",
            )
        )
        scheduler = lifecycle_vasp_scheduler_projection(
            monitor_snapshot,
            enabled=include_scheduler,
            job_ids=job_ids,
        )
        progress = lifecycle_vasp_progress_projection(
            monitor_snapshot,
            enabled=include_progress,
            workdirs=workdirs,
        )
    else:
        scheduler_args = merge_lifecycle_arguments(
            {"target": target, "job_ids": job_ids, "include_sacct": True},
            arguments.get("scheduler_arguments"),
            ["target", "job_ids", "include_sacct"],
        )
        progress_args = merge_lifecycle_arguments(
            {"target": target, "job_ids": job_ids},
            arguments.get("progress_arguments"),
            ["target", "job_ids"],
        )
        scheduler_target_tool = lifecycle_target_tool(
            "remote-cluster", "remote_gaussian_status", scheduler_args
        )
        progress_target_tool = lifecycle_target_tool(
            "gaussian", "remote_gaussian_progress", progress_args
        )
        if not execute:
            return lifecycle_planned_response(
                engine=engine,
                action="status",
                target_tool=scheduler_target_tool,
                extra={
                    "progress_target_tool": progress_target_tool,
                    "status_execution_required": True,
                },
            )
        status_remote_read_required = (
            include_scheduler
            and bool(job_ids or scheduler_args.get("fixture_stdout"))
            and lifecycle_status_call_requires_remote_authorization(
                tool="remote_gaussian_status", arguments=scheduler_args
            )
        ) or (
            include_progress
            and bool(progress_args.get("job_ids"))
            and lifecycle_status_call_requires_remote_authorization(
                tool="remote_gaussian_progress", arguments=progress_args
            )
        )
        if status_remote_read_required:
            authorization_block = lifecycle_status_authorization_block(
                engine=engine,
                arguments=arguments,
                scheduler_target_tool=scheduler_target_tool,
                progress_target_tool=progress_target_tool,
            )
            if authorization_block is not None:
                return authorization_block
        scheduler = (
            lifecycle_delegate_tool(
                server="remote-cluster",
                tool="remote_gaussian_status",
                arguments=scheduler_args,
            )
            if include_scheduler and (job_ids or scheduler_args.get("fixture_stdout"))
            else lifecycle_skip("job_ids_missing_or_scheduler_disabled", server="remote-cluster")
        )
        progress = (
            lifecycle_delegate_tool(
                server="gaussian",
                tool="remote_gaussian_progress",
                arguments=progress_args,
            )
            if include_progress and progress_args.get("job_ids")
            else lifecycle_skip(
                "job_ids_missing_or_progress_disabled",
                server="gaussian",
                tool="remote_gaussian_progress",
            )
        )
    monitoring = lifecycle_monitoring_evidence_summary(
        scheduler=scheduler,
        progress=progress,
    )
    observation = scheduler_observation(scheduler, job_ids)
    diagnosis = None
    if arguments.get("include_failure_diagnosis", True):
        diagnosis = quantum_failure_diagnosis(
            engine=engine,
            observation=observation,
            arguments=arguments,
            remote_root=optional_string(arguments.get("remote_root"))
            or remote_project_root_for_target(
                arguments.get("target"),
                fallback_root=REMOTE_PROJECT_ROOT,
            )[0],
            run_remote=run_remote_process,
        )
    return {
        "status": monitoring["status"],
        "schema_version": "chem_compute_real_run_status.v1",
        "engine": engine,
        "action": "status",
        "scheduler": scheduler,
        "scheduler_observation": observation,
        "job_ids": job_ids,
        **({"job_id": job_ids[0]} if len(job_ids) == 1 else {}),
        "scheduler_terminal_confirmed": observation["terminal_confirmed"],
        **({"failure_diagnosis": diagnosis} if diagnosis is not None else {}),
        "progress": progress,
        **({"monitor_snapshot": monitor_snapshot} if monitor_snapshot is not None else {}),
        "monitoring_evidence_status": monitoring["monitoring_evidence_status"],
        "status_evidence_complete": monitoring["status_evidence_complete"],
        "status_evidence_blockers": monitoring["status_evidence_blockers"],
        "scheduler_evidence_observed": monitoring["scheduler_evidence_observed"],
        "engine_progress_evidence_observed": monitoring["engine_progress_evidence_observed"],
        "status_evidence_required": monitoring["status_evidence_required"],
        "side_effects_executed": False,
        "mutating_side_effects_executed": False,
        **lifecycle_boundary_fields(),
    }


def chem_compute_real_run_preview(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    path = optional_string(arguments.get("path")) or optional_string(arguments.get("log_path"))
    if not path:
        return lifecycle_planned_response(
            engine=engine,
            action="preview",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["preview_path_required"]},
        )
    if engine == "gaussian":
        server = "remote-cluster"
        tool = "remote_gaussian_tail_log"
        target_args = {
            "target": arguments.get("target"),
            "backend": arguments.get("backend"),
            "log_path": path,
            "lines": arguments.get("lines") or 200,
        }
    elif engine == "vasp":
        server = "remote-cluster"
        tool = "remote_tail_file"
        target_args = {
            "target": arguments.get("target"),
            "path": path,
            "lines": arguments.get("lines") or 200,
        }
    else:
        return lifecycle_planned_response(
            engine=engine,
            action="preview",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )
    target_args = {key: value for key, value in target_args.items() if value is not None}
    target_tool = lifecycle_target_tool(server, tool, target_args)
    if not bool(arguments.get("execute")):
        return lifecycle_planned_response(
            engine=engine,
            action="preview",
            target_tool=target_tool,
            extra={"preview_execution_required": True},
        )
    backend = str(arguments.get("backend") or "remote").lower()
    ticket_path_value = optional_string(arguments.get("authorization_ticket_path"))
    # Log tailing is read-only.  It may proceed without a user-authored
    # ticket; remote path and transport checks remain enforced by the target
    # tool.  Explicit ticket paths are still validated below.
    if backend != "local" and ticket_path_value:
        ticket_path = Path(ticket_path_value).expanduser()
        if not ticket_path.exists() or not ticket_path.is_file():
            return lifecycle_planned_response(
                engine=engine,
                action="preview",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "blockers": ["authorization_ticket_path_missing"],
                    "authorization_ticket_path": str(ticket_path),
                    "authorization_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "read_only_preview_executed": False,
                    "remote_read_executed": False,
                    "claim_release_performed": False,
                },
            )
    delegated = lifecycle_delegate_tool(server=server, tool=tool, arguments=target_args)
    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    preview_succeeded = delegated.get("call_status") == "ok" and str(
        result.get("status") or ""
    ).lower() in {"ok", "completed", "partial_ok"}
    return lifecycle_result_response(
        engine=engine,
        action="preview",
        target_tool=target_tool,
        delegated=delegated,
        extra={
            "read_only_preview_executed": preview_succeeded,
            "remote_read_executed": backend != "local" and preview_succeeded,
        },
    )
