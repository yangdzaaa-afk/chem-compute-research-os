"""Scheduler observations and bounded log reads with injected execution."""

from __future__ import annotations

from datetime import UTC, datetime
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
)
from chem_mcp_shared import (
    REMOTE_PROJECT_ROOT,
    JsonDict,
    build_guarded_remote_tail_command,
    extract_remote_path_probe_marker,
    is_remote_sensitive_content_name,
    project_transport_receipt,
    remote_project_root_for_target,
    remote_read_path_blocker,
)
from mcp_operation_values import normalize_remote_target, optional_string, quote_linux_args
from mcp_paths import PROJECT_ROOT as PROJECT_ROOT
from mcp_remote_admission import (
    ENGINE_SPECIFIC_SCHEDULER_SUBMIT_COMMANDS,
    admit_remote_mutation,
    canonical_remote_mutation_command,
    engine_specific_submit_required,
)


def remote_tail_scheduler_logs(
    arguments: JsonDict, *, process_executor, remote_executor
) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    log_path = str(arguments["log_path"])
    lines = int(arguments.get("lines") or 80)
    if backend == "local":
        path = Path(log_path).resolve()
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
        return {"status": "ok", "backend": backend, "path": str(path), "lines": content}
    result = remote_tail_file(
        {
            "target": arguments.get("target"),
            "path": log_path,
            "lines": lines,
            "timeout_seconds": arguments.get("timeout_seconds") or 60,
        },
        process_executor=process_executor,
        remote_executor=remote_executor,
    )
    result["backend"] = backend
    return result


def remote_scheduler(arguments: JsonDict, *, process_executor, remote_executor) -> JsonDict:
    scheduler_command = str(arguments["scheduler_command"])
    if scheduler_command in ENGINE_SPECIFIC_SCHEDULER_SUBMIT_COMMANDS:
        return engine_specific_submit_required(
            entrypoint="remote_scheduler",
            requested_command=scheduler_command,
        )
    allowed = {
        "squeue",
        "sstat",
        "sinfo",
        "sacct",
        "scontrol",
        "scancel",
        "qstat",
        "qdel",
        "pbsnodes",
    }
    if scheduler_command not in allowed:
        return {
            "status": "BLOCK",
            "failure_class": "unsupported_scheduler_command",
            "scheduler_command": scheduler_command,
            "blockers": ["unsupported_scheduler_command"],
            "supported_commands": sorted(allowed | ENGINE_SPECIFIC_SCHEDULER_SUBMIT_COMMANDS),
            "message": f"unsupported scheduler command: {scheduler_command}",
            "remote_scheduler_mutation_executed": False,
            "side_effect_level": "P0_readonly",
        }
    if scheduler_command in {"sbatch", "qsub"}:
        return {
            "status": "BLOCK",
            "failure_class": "engine_specific_submit_required",
            "scheduler_command": scheduler_command,
            "blockers": ["engine_specific_submit_required"],
            "recommended_tools": [
                "submit_canonical_vasp_task",
                "remote_submit_canonical_vasp_task",
                "remote_submit_gaussian_slurm",
            ],
            "message": (
                "Generic scheduler submission cannot prove engine input, structure, "
                "parameter, and provenance gates. Use the matching engine safe-submit tool."
            ),
            "remote_scheduler_mutation_executed": False,
            "side_effect_level": "P0_readonly",
        }
    args = [str(arg) for arg in arguments.get("args") or []]
    if scheduler_command == "scontrol" and (
        not args
        or args[0].lower() != "show"
        or any(item.lower() in {"update", "requeue", "hold", "release", "notify"} for item in args)
    ):
        return {
            "status": "BLOCK",
            "failure_class": "unsupported_scheduler_query",
            "scheduler_command": scheduler_command,
            "blockers": ["scontrol_read_only_show_required"],
            "message": "Only scontrol show queries are available through remote_scheduler.",
            "remote_scheduler_mutation_executed": False,
            "side_effect_level": "P0_readonly",
        }
    if scheduler_command == "sstat":
        job_id, error = _remote_scheduler_sstat_job_id(args)
        if error:
            return {
                "status": "BLOCK",
                "failure_class": "invalid_sstat_request",
                "scheduler_command": scheduler_command,
                "blockers": [error],
                "message": "sstat requires one validated Slurm job or step ID",
                "remote_scheduler_mutation_executed": False,
                "side_effect_level": "P0_readonly",
            }
        args = [
            "--noheader",
            "--parsable2",
            f"--jobs={job_id}",
            "--format=JobID,AllocCPUS,MaxRSS,AveRSS,AveCPU",
        ]
    mutation_commands = {"scancel", "qdel"}
    side_effect_level = (
        "P4_scheduler_mutation" if scheduler_command in mutation_commands else "P3_remote_probe"
    )
    target = normalize_remote_target(optional_string(arguments.get("target")))
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    if scheduler_command in mutation_commands:
        workdir = optional_string(arguments.get("workdir"))
        expected_artifacts = [str(item) for item in arguments.get("expected_outputs") or []]
        resources = dict(arguments.get("resources") or {})
        remote_paths = [workdir] if workdir else []
        candidate = canonical_remote_mutation_command(
            "remote_scheduler",
            scheduler_command=scheduler_command,
            args=args,
            workdir=workdir,
            timeout_seconds=timeout_seconds,
            resources=resources,
            expected_artifacts=expected_artifacts,
        )
        block, _authorization = admit_remote_mutation(
            arguments,
            action=f"remote_scheduler:{scheduler_command}",
            command_candidate=candidate,
            target=target,
            remote_paths=remote_paths,
            timeout_seconds=timeout_seconds,
            expected_artifacts=expected_artifacts,
            side_effect_level=side_effect_level,
        )
        if block:
            return block
    result = remote_executor(
        target=target,
        remote_command=quote_linux_args([scheduler_command, *args]),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id=scheduler_command,
        side_effect_level=side_effect_level,
    )
    if scheduler_command == "sstat":
        return _structure_sstat_result(result, requested_job_id=job_id)
    return result


def _remote_scheduler_sstat_job_id(args: list[str]) -> tuple[str | None, str | None]:
    """Accept a single Slurm ID and harmless output-format flags only."""
    import re

    job_ids: list[str] = []
    allowed_fields = {"JobID", "AllocCPUS", "MaxRSS", "AveRSS", "AveCPU"}
    index = 0
    while index < len(args):
        item = args[index]
        if item in {"-j", "--jobs"}:
            index += 1
            if index >= len(args):
                return None, "sstat_job_id_missing"
            job_ids.append(args[index])
        elif item.startswith("--jobs="):
            job_ids.append(item.partition("=")[2])
        elif item in {"-n", "--noheader", "-P", "--parsable2"}:
            pass
        elif item.startswith("--format="):
            fields = item.partition("=")[2].split(",")
            if not fields or any(field not in allowed_fields for field in fields):
                return None, "sstat_format_not_supported"
        elif item == "--format":
            index += 1
            if index >= len(args) or any(
                field not in allowed_fields for field in args[index].split(",")
            ):
                return None, "sstat_format_not_supported"
        else:
            job_ids.append(item)
        index += 1
    if len(job_ids) != 1:
        return None, "sstat_requires_exactly_one_job_id"
    job_id = job_ids[0]
    if not re.fullmatch(r"[0-9]+(?:_[0-9]+)?(?:\.[0-9]+)?(?:\+[0-9]+)?", job_id):
        return None, "sstat_job_id_invalid"
    return job_id, None


def _structure_sstat_result(result: JsonDict, *, requested_job_id: str) -> JsonDict:
    import re
    from datetime import UTC, datetime

    observed_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    stdout = str(result.get("stdout") or "")
    rows: list[JsonDict] = []
    for line in stdout.splitlines():
        # Keep empty trailing fields: Slurm may leave a metric unavailable while
        # still returning the complete parsable2 row.
        fields = line.strip().split("|")
        if len(fields) != 5:
            continue
        job_step_id, alloc_cpus, max_rss, ave_rss, ave_cpu = fields
        metrics: JsonDict = {}
        cpu_match = re.fullmatch(r"[0-9]+", alloc_cpus.strip())
        metrics["alloc_cpus"] = {
            "raw_value": alloc_cpus,
            "value": int(alloc_cpus) if cpu_match else None,
            "unit": "CPU",
            "status": "available" if cpu_match else "missing",
        }
        for name, raw in (("max_rss", max_rss), ("ave_rss", ave_rss)):
            memory_match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)([KMGT]?)", raw.strip())
            metrics[name] = {
                "raw_value": raw,
                "value": float(memory_match.group(1)) if memory_match else None,
                "unit": memory_match.group(2) if memory_match else None,
                "status": "available" if memory_match else "missing",
            }
        metrics["ave_cpu"] = {
            "raw_value": ave_cpu,
            "value": ave_cpu or None,
            "unit": "Slurm elapsed CPU time",
            "status": "available" if ave_cpu.strip() else "missing",
        }
        rows.append({"job_step_id": job_step_id, "metrics": metrics})
    missing = [
        f"{row['job_step_id']}:{name}"
        for row in rows
        for name, metric in row["metrics"].items()
        if metric["status"] == "missing"
    ]
    usage_status = "available" if rows and not missing else "partial" if rows else "no_statistics"
    return {
        **result,
        "requested_job_id": requested_job_id,
        "statistics_source": "Slurm sstat",
        "observed_at": observed_at,
        "usage_status": usage_status,
        "job_steps": rows,
        "missing_metrics": missing,
        "metric_semantics": {
            "alloc_cpus": "allocated CPUs for the reported Slurm step",
            "max_rss": "step maximum resident memory; Slurm memory unit is preserved",
            "ave_rss": "step average resident memory; Slurm memory unit is preserved",
            "ave_cpu": "step average CPU time string as reported by Slurm",
            "not_node_capacity_or_requested_memory": True,
        },
    }


def remote_tail_file(arguments: JsonDict, *, process_executor, remote_executor) -> JsonDict:
    if "path" not in arguments:
        if "paths" in arguments:
            return {
                "status": "BLOCK",
                "failure_class": "schema_error",
                "blockers": ["remote_tail_file_requires_path_not_paths"],
                "message": "remote_tail_file requires path, not paths",
            }
        return {
            "status": "BLOCK",
            "failure_class": "schema_error",
            "blockers": ["remote_tail_file_path_required"],
            "message": "remote_tail_file requires path",
        }
    lines = int(arguments.get("lines") or 200)
    path = str(arguments["path"])
    missing_policy = TransportMissingPolicy(
        str(arguments.get("missing_policy") or TransportMissingPolicy.REQUIRED)
    )
    target = normalize_remote_target(optional_string(arguments.get("target")))
    explicit_root = optional_string(arguments.get("remote_root"))
    configured_root, root_error = remote_project_root_for_target(
        target, fallback_root=REMOTE_PROJECT_ROOT
    )
    remote_root = explicit_root or configured_root or ""
    if explicit_root:
        root_error = None
    observed_at = datetime.now(UTC)

    def finalize(
        payload: JsonDict,
        observation: TransportPathObservation,
        *,
        limitations: tuple[str, ...] = (),
    ) -> JsonDict:
        client_workdir = str(
            payload.get("client_workdir") or payload.get("workdir") or PROJECT_ROOT
        )
        payload.pop("workdir", None)
        payload["observed_at"] = observed_at.isoformat().replace("+00:00", "Z")
        return project_transport_receipt(
            payload,
            operation=TransportOperation.TAIL_READ,
            execution_location=TransportExecutionLocation.REMOTE_TARGET,
            transport=TransportKind.SSH_COMMAND,
            target=target,
            client_workdir=client_workdir,
            observations=(observation,),
            observed_at=observed_at,
            limitations=limitations,
        )

    if missing_policy == TransportMissingPolicy.NOT_APPLICABLE:
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.NOT_APPLICABLE,
            requested_path=None,
            resolved_path=None,
            missing_policy=TransportMissingPolicy.NOT_APPLICABLE,
            status=TransportPathStatus.NOT_APPLICABLE,
            exists=None,
        )
        return finalize(
            {
                "status": "not_applicable",
                "failure_class": None,
                "path": path,
                "resolved_path": None,
                "exists": None,
                "missing_policy": missing_policy.value,
                "exit_code": None,
                "stdout": "",
                "stderr": "",
                "can_promote_to_success": False,
            },
            observation,
            limitations=("transport_not_invoked_missing_policy_not_applicable",),
        )

    blocker = root_error or remote_read_path_blocker(path, remote_root=remote_root)
    if not blocker and is_remote_sensitive_content_name(path):
        blocker = "remote_sensitive_content_forbidden"
    if blocker:
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=path,
            resolved_path=None,
            missing_policy=missing_policy,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class=blocker,
                message="remote path was rejected before transport",
                retryable=False,
            ),
        )
        return finalize(
            {
                "status": "BLOCK",
                "failure_class": "remote_read_policy",
                "blockers": [blocker],
                "path": path,
                "resolved_path": None,
                "exists": None,
                "missing_policy": missing_policy.value,
                "stdout": "",
                "stderr": "",
                "can_promote_to_success": False,
            },
            observation,
            limitations=("transport_not_invoked_local_policy_block",),
        )
    result = remote_executor(
        target=target,
        remote_command=build_guarded_remote_tail_command(
            path=path, lines=lines, remote_root=remote_root
        ),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="tail",
        side_effect_level="P3_remote_read",
        observed_at=observed_at,
    )
    marker, cleaned_stderr = extract_remote_path_probe_marker(str(result.get("stderr") or ""))
    payload = {
        **result,
        "path": path,
        "resolved_path": None,
        "exists": None,
        "missing_policy": missing_policy.value,
        "stderr": cleaned_stderr,
        "can_promote_to_success": False,
    }
    if marker is None:
        failure_class = str(result.get("failure_class") or "remote_path_probe_protocol_error")
        if str(result.get("status") or "").lower() in {"completed", "ok"}:
            payload["status"] = "failed"
            payload["failure_class"] = failure_class
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=path,
            resolved_path=None,
            missing_policy=missing_policy,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class=failure_class,
                message="remote tail transport did not return a valid path observation",
                retryable=failure_class in {"launch_error", "timeout"},
            ),
        )
    elif marker.status == TransportPathStatus.OBSERVED:
        payload["resolved_path"] = marker.resolved_path
        payload["exists"] = True
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=path,
            resolved_path=marker.resolved_path,
            missing_policy=missing_policy,
            status=TransportPathStatus.OBSERVED,
            exists=True,
        )
    elif marker.status == TransportPathStatus.MISSING:
        payload["exists"] = False
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=path,
            resolved_path=None,
            missing_policy=missing_policy,
            status=TransportPathStatus.MISSING,
            exists=False,
        )
        if missing_policy == TransportMissingPolicy.REQUIRED:
            payload["status"] = "BLOCK"
            payload["failure_class"] = "remote_required_file_missing"
            payload["blockers"] = ["remote_required_file_missing"]
        else:
            payload["status"] = "completed"
            payload["failure_class"] = None
            payload.pop("blockers", None)
    else:
        failure_class = marker.failure_class or "remote_path_probe_protocol_error"
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=path,
            resolved_path=None,
            missing_policy=missing_policy,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class=failure_class,
                message="remote path observation failed before content was read",
                retryable=False,
            ),
        )
        if failure_class == "remote_path_root_escape":
            payload["status"] = "BLOCK"
            payload["failure_class"] = "remote_read_policy"
            payload["blockers"] = [failure_class]
        else:
            payload["status"] = "failed"
            payload["failure_class"] = failure_class
            payload.pop("blockers", None)
    return finalize(payload, observation)
