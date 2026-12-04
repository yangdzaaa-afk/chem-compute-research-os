from __future__ import annotations

import posixpath
import re
import tempfile
import uuid
from pathlib import Path

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_compute_core.project_runtime_ports import (
    authorization_record_execution,
    build_remote_log_tail_command,
    decode_remote_log_tails,
    parse_sacct_jobs,
    record_daily_execution,
    record_project_execution,
    run_process,
    run_remote_process,
    validate_authorization_ticket_scope,
    validate_project_lease_scope,
)
from chem_compute_core.runtime_support import (
    B_DRIVE_MAIN_PYTHON,
    REMOTE_PROJECT_ROOT,
    JsonDict,
    ToolSpec,
    normalize_remote_target,
    object_schema,
    optional_string,
    quote_linux,
    quote_linux_args,
    read_audit_text,
)

from chem_compute_md.gromacs_commands import (
    _gromacs_analysis_command as _gromacs_analysis_command,
)
from chem_compute_md.gromacs_commands import (
    _gromacs_submit_command as _gromacs_submit_command,
)
from chem_compute_md.gromacs_output_observation import (
    _gromacs_analysis_input_identity as _gromacs_analysis_input_identity,
)
from chem_compute_md.gromacs_output_observation import (
    _gromacs_scientific_warnings as _gromacs_scientific_warnings,
)
from chem_compute_md.gromacs_output_observation import (
    _parse_gromacs_artifact_manifest as _parse_gromacs_artifact_manifest,
)
from chem_compute_md.gromacs_output_observation import (
    _parse_job_id as _parse_job_id,
)
from chem_compute_md.gromacs_request_plan import (
    _JOB_ID_RE as _JOB_ID_RE,
)
from chem_compute_md.gromacs_request_plan import (
    _SAFE_BASENAME_RE as _SAFE_BASENAME_RE,
)
from chem_compute_md.gromacs_request_plan import (
    _SAFE_MODULE_RE as _SAFE_MODULE_RE,
)
from chem_compute_md.gromacs_request_plan import (
    GROMACS_ANALYSIS_KINDS as GROMACS_ANALYSIS_KINDS,
)
from chem_compute_md.gromacs_request_plan import (
    GROMACS_ANALYSIS_SOURCE_SUFFIXES as GROMACS_ANALYSIS_SOURCE_SUFFIXES,
)
from chem_compute_md.gromacs_request_plan import (
    GROMACS_DEFAULT_ARTIFACTS as GROMACS_DEFAULT_ARTIFACTS,
)
from chem_compute_md.gromacs_request_plan import (
    GROMACS_MAX_CPUS as GROMACS_MAX_CPUS,
)
from chem_compute_md.gromacs_request_plan import (
    GROMACS_MAX_NODES as GROMACS_MAX_NODES,
)
from chem_compute_md.gromacs_request_plan import (
    GROMACS_MAX_WALLTIME_SECONDS as GROMACS_MAX_WALLTIME_SECONDS,
)
from chem_compute_md.gromacs_request_plan import (
    _declared_ssh_hosts as _declared_ssh_hosts,
)
from chem_compute_md.gromacs_request_plan import (
    _gromacs_remote_path as _gromacs_remote_path,
)
from chem_compute_md.gromacs_request_plan import (
    _gromacs_resource_scope as _gromacs_resource_scope,
)
from chem_compute_md.gromacs_request_plan import (
    _gromacs_resources as _gromacs_resources,
)
from chem_compute_md.gromacs_request_plan import (
    _gromacs_run_plan as _gromacs_run_plan,
)
from chem_compute_md.gromacs_request_plan import (
    _positive_resource as _positive_resource,
)
from chem_compute_md.gromacs_request_plan import (
    _remote_path_has_control_characters as _remote_path_has_control_characters,
)
from chem_compute_md.gromacs_request_plan import (
    _walltime_seconds as _walltime_seconds,
)
from chem_compute_md.msd_profile import GromacsMsdParameters, supported_gromacs_msd_version
from chem_compute_md.rdf_profile import GromacsRdfParameters

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="md_engine_profile",
            description="Return audited MD engine availability for OpenMM, GROMACS, LAMMPS, and CP2K.",
            input_schema=object_schema({}),
            handler=md_engine_profile,
        ),
        ToolSpec(
            name="md_engine_openmm_probe",
            description="Probe local OpenMM import and version in the audited main Python environment.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=md_engine_openmm_probe,
        ),
        ToolSpec(
            name="md_system_preflight",
            description=(
                "Check whether MD system/topology/force-field/backend references are declared. "
                "Does not validate referenced files or system runnability; not required before GROMACS submit."
            ),
            input_schema=object_schema(
                {
                    "system_asset_ref": {"type": "string"},
                    "topology_ref": {"type": "string"},
                    "coordinate_ref": {"type": "string"},
                    "force_field_ref": {"type": "string"},
                    "box_ref": {"type": "string"},
                    "backend_profile_ref": {"type": "string"},
                    "trajectory_ref": {"type": "string"},
                    "parameters": {"type": "object"},
                    "resources": {"type": "object"},
                    "task_id": {"type": "string"},
                }
            ),
            handler=md_system_preflight,
        ),
        ToolSpec(
            name="md_engine_gromacs_remote_smoke",
            description="Run short remote GROMACS module/executable smoke.",
            input_schema=remote_schema("GROMACS/2022", "gmx"),
            handler=md_engine_gromacs_remote_smoke,
        ),
        ToolSpec(
            name="md_engine_gromacs_run",
            description=(
                "Submit one complete GROMACS TPR with operation=submit and execute=true in one call. "
                "Use preview only when a plan is requested; no prior md_system_preflight call is required. "
                "Also inspect, collect or analyze a remote run. The local machine never runs GROMACS."
            ),
            input_schema=object_schema(
                {
                    "operation": {
                        "type": "string",
                        "enum": ["preview", "submit", "status", "collect", "analyze"],
                    },
                    "target": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "tpr_path": {"type": "string"},
                    "expected_input_identity": {"type": "object"},
                    "deffnm": {"type": "string"},
                    "job_name": {"type": "string"},
                    "job_id": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "runtime_prefix": {"type": "string", "minLength": 1},
                    "resources": {"type": "object"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "analysis_kind": {"type": "string", "enum": ["energy", "msd", "rdf"]},
                    **GromacsRdfParameters.model_json_schema()["properties"],
                    **GromacsMsdParameters.model_json_schema()["properties"],
                    "analysis_source_path": {"type": "string"},
                    "analysis_output_name": {"type": "string"},
                    "analysis_dir": {"type": "string"},
                    "analysis_selection": {"type": "string", "minLength": 1, "maxLength": 120},
                    "analysis_index_path": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_root": {"type": "string"},
                    "execute": {"type": "boolean"},
                    "run_id": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["operation", "remote_workdir"],
            ),
            handler=md_engine_gromacs_run,
        ),
        ToolSpec(
            name="md_engine_lammps_remote_smoke",
            description="Run short remote LAMMPS module/executable smoke.",
            input_schema=remote_schema("LAMMPS/2Jul2021", "lmp"),
            handler=md_engine_lammps_remote_smoke,
        ),
        ToolSpec(
            name="md_engine_cp2k_remote_smoke",
            description="Run short remote CP2K module/executable smoke.",
            input_schema=remote_schema("CP2K/8.2-toolchain", "cp2k"),
            handler=md_engine_cp2k_remote_smoke,
        ),
    ]


def remote_schema(_module: str, _executable: str) -> JsonDict:
    return object_schema(
        {
            "target": {"type": "string"},
            "module": {"type": "string"},
            "executable": {"type": "string"},
            "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
        }
    )


def md_engine_profile(_arguments: JsonDict) -> JsonDict:
    audit_text = read_audit_text("cluster-yzw-audit.txt")
    return md_engine_boundary_payload(
        {
            "status": "ok",
            "local": {"python": MAIN_PYTHON, "openmm": "main-python audit"},
            "remote": {
                "target": "yzw-cluster",
                "module_hints": [
                    item
                    for item in ["GROMACS/2022", "LAMMPS/2Jul2021", "CP2K/8.2-toolchain"]
                    if item in audit_text
                ],
                "executables_seen": [
                    item
                    for item in ["gmx", "gmx_mpi", "lmp", "lmp_mpi", "cp2k", "cp2k.psmp"]
                    if item in audit_text
                ],
            },
        }
    )


def md_engine_openmm_probe(arguments: JsonDict) -> JsonDict:
    code = """
import json
import tempfile
import openmm
print(json.dumps({"openmm": getattr(openmm, "__version__", "unknown")}))
"""
    result = run_process(
        command=[MAIN_PYTHON, "-c", code],
        workdir=tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="openmm-probe",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="OpenMM import/version probe only",
    )
    return md_engine_boundary_payload(
        result, evidence_ceiling="developer_tool_md_import_probe_only"
    )


def md_system_preflight(arguments: JsonDict) -> JsonDict:
    required_refs = [
        "system_asset_ref",
        "topology_ref",
        "coordinate_ref",
        "force_field_ref",
        "box_ref",
        "backend_profile_ref",
    ]
    refs = {field: optional_string(arguments.get(field)) for field in required_refs}
    missing = [field for field, value in refs.items() if not value]
    blockers = ["md_system_readiness_refs_missing"] if missing else []
    trajectory_ref = optional_string(arguments.get("trajectory_ref"))
    trajectory_blockers = [] if trajectory_ref else ["trajectory_not_produced"]
    return md_engine_boundary_payload(
        {
            "status": "PASS" if not blockers else "BLOCK",
            "references_declared": not blockers,
            "references_validated": False,
            "runnable_system_verified": False,
            **refs,
            "missing_refs": missing,
            "blockers": blockers,
            "trajectory_readiness": {
                "status": "PASS" if trajectory_ref else "BLOCK",
                "trajectory_ref": trajectory_ref,
                "blockers": trajectory_blockers,
                "qualification_boundary": (
                    "Checks trajectory_ref presence only; the referenced trajectory is not read or validated"
                ),
            },
            "qualification_boundary": (
                "Checks reference presence only; does not read referenced files, verify a runnable system, "
                "run MD, validate force-field science, or release claim evidence"
            ),
        },
        evidence_ceiling="developer_tool_md_system_readiness_only",
    )


def md_engine_gromacs_remote_smoke(arguments: JsonDict) -> JsonDict:
    return remote_engine_probe(
        arguments, default_module="GROMACS/2022", default_executable="gmx_mpi"
    )


GROMACS_ASSIST_MAX_NODES = 1
GROMACS_ASSIST_MAX_CPUS = 16
GROMACS_ASSIST_MAX_WALLTIME_SECONDS = 30 * 60
GROMACS_ASSIST_RESOURCE_KEYS = frozenset(
    {"nodes", "cpus_per_task", "cpus", "ntasks", "mem", "walltime", "partition"}
)


def _gromacs_execution_mode(arguments: JsonDict) -> ExecutionMode:
    return active_execution_mode() or normalize_execution_mode(
        arguments.get("execution_mode"), default=configured_execution_mode()
    )


def _gromacs_project_log_arguments(
    arguments: JsonDict, *, plan: JsonDict, run_id: str
) -> JsonDict | None:
    lease_path = optional_string(arguments.get("project_lease_path"))
    operation = optional_string(arguments.get("project_operation"))
    if not lease_path or not operation:
        return None
    remote_paths = [str(plan["remote_workdir"])]
    if plan.get("operation") != "analyze" or plan.get("analysis_kind") in {"msd", "rdf"}:
        remote_paths.append(str(plan["tpr_path"]))
    if plan.get("analysis_source_path"):
        remote_paths.append(str(plan["analysis_source_path"]))
    if plan.get("analysis_index_path"):
        remote_paths.append(str(plan["analysis_index_path"]))
    return {
        "project_lease_path": lease_path,
        "lease_id": arguments.get("lease_id"),
        "project_root": arguments.get("project_root"),
        "run_id": run_id,
        "operation": operation,
        "action": str(plan.get("operation") or "md_engine_gromacs_run"),
        "engine": "md",
        "target": str(plan["target"]),
        "task_path": str(plan["remote_workdir"]),
        "remote_paths": list(dict.fromkeys(remote_paths)),
        "resources": _gromacs_resource_scope(plan),
        "job_id": plan.get("job_id"),
    }


def _record_gromacs_project_event(
    arguments: JsonDict,
    *,
    plan: JsonDict,
    run_id: str,
    event: str,
    status: str,
    result_summary: str | None = None,
) -> JsonDict | None:
    record_arguments = _gromacs_project_log_arguments(arguments, plan=plan, run_id=run_id)
    if record_arguments is None:
        return None
    return record_project_execution(
        {
            **record_arguments,
            "event": event,
            "status": status,
            "result_summary": result_summary or status,
        }
    )


def md_engine_gromacs_run(arguments: JsonDict) -> JsonDict:
    """Run a bounded GROMACS request through the cluster-provided executable.

    This handler owns the engine command shape. It intentionally does not install
    or import a local MD runtime and never accepts caller-supplied shell text.
    """

    operation = str(arguments.get("operation") or "").strip().lower()
    run_id = optional_string(arguments.get("run_id")) or f"md-gromacs-{uuid.uuid4().hex[:16]}"
    plan, blockers = _gromacs_run_plan(arguments, run_id=run_id)
    if operation == "submit" and _gromacs_execution_mode(arguments) in {
        ExecutionMode.ASSIST,
        ExecutionMode.REPRODUCIBLE,
    }:
        blockers.extend(_gromacs_assist_submit_blockers(arguments, plan))
    if blockers:
        return md_engine_boundary_payload(
            {
                "status": "BLOCK",
                "operation": operation,
                "run_id": run_id,
                "plan": plan,
                "blockers": sorted(set(blockers)),
                "submission_performed": False,
                "collection_performed": False,
                "scientific_warnings": [],
            },
            evidence_ceiling="developer_tool_md_gromacs_boundary_only",
        )

    if operation == "preview":
        return md_engine_boundary_payload(
            {
                "status": "planned",
                "operation": operation,
                "run_id": run_id,
                "plan": plan,
                "submission_performed": False,
                "collection_performed": False,
                "scientific_warnings": _gromacs_scientific_warnings(),
            },
            evidence_ceiling="developer_tool_md_gromacs_plan_only",
        )

    if operation == "status":
        return _gromacs_status(arguments, plan=plan, run_id=run_id)

    if operation == "analyze":
        return _gromacs_analyze(arguments, plan=plan, run_id=run_id)

    if operation == "collect":
        return _gromacs_collect(arguments, plan=plan, run_id=run_id)

    if operation != "submit":
        return md_engine_boundary_payload(
            {
                "status": "BLOCK",
                "operation": operation,
                "run_id": run_id,
                "plan": plan,
                "blockers": ["gromacs_operation_unsupported"],
                "submission_performed": False,
                "collection_performed": False,
            },
            evidence_ceiling="developer_tool_md_gromacs_boundary_only",
        )

    if arguments.get("execute") is not True:
        return md_engine_boundary_payload(
            {
                "status": "planned",
                "operation": operation,
                "run_id": run_id,
                "plan": plan,
                "submission_required": True,
                "submission_performed": False,
                "collection_performed": False,
                "scientific_warnings": _gromacs_scientific_warnings(),
            },
            evidence_ceiling="developer_tool_md_gromacs_plan_only",
        )

    authorization = _gromacs_authorization(arguments, plan=plan, operation="submit")
    if authorization.get("status") not in {"authorized", "not_required"}:
        return md_engine_boundary_payload(
            {
                "status": "BLOCK",
                "operation": operation,
                "run_id": run_id,
                "plan": plan,
                "authorization": authorization,
                "blockers": list(authorization.get("blockers") or ["authorization_required"]),
                "submission_performed": False,
                "collection_performed": False,
            },
            evidence_ceiling="developer_tool_md_gromacs_boundary_only",
        )

    mode = _gromacs_execution_mode(arguments)
    daily_bounded_submit = authorization.get("status") == "not_required"
    project_record = _gromacs_project_log_arguments(arguments, plan=plan, run_id=run_id)
    record_arguments = {
        "ticket_path": optional_string(arguments.get("authorization_ticket_path")),
        "command": "md_engine_gromacs_run",
        "target": plan["target"],
        "run_id": run_id,
    }
    try:
        if project_record is not None:
            started = _record_gromacs_project_event(
                arguments, plan=plan, run_id=run_id, event="started", status="started"
            )
        elif daily_bounded_submit:
            started = record_daily_execution(
                arguments,
                run_id=run_id,
                command="md_engine_gromacs_run",
                target=str(plan["target"]),
                status="started",
                execution_mode=mode.value,
            )
        else:
            started = authorization_record_execution({**record_arguments, "status": "started"})
    except Exception as exc:
        started = {"status": "failed", "error": type(exc).__name__}
    if started is None or started.get("status") != "ok":
        return md_engine_boundary_payload(
            {
                "status": "BLOCK",
                "blockers": ["execution_record_not_saved"],
                "execution_record": started,
                "submission_performed": False,
            }
        )
    command = _gromacs_submit_command(plan)
    execution = run_remote_process(
        target=plan["target"],
        remote_command=command,
        timeout_seconds=plan["timeout_seconds"],
        tool_id="md-gromacs-submit",
        side_effect_level="P5_remote_scheduler_write",
    )
    job_id = _parse_job_id(str(execution.get("stdout") or ""))
    status = "submitted" if execution.get("status") == "completed" and job_id else "failed"
    blockers = (
        [] if status == "submitted" else ["gromacs_scheduler_submit_failed_check_lock_before_retry"]
    )
    try:
        if project_record is not None:
            record = _record_gromacs_project_event(
                arguments,
                plan=plan,
                run_id=run_id,
                event="completed" if status == "submitted" else "failed",
                status=status,
                result_summary=status,
            )
        elif daily_bounded_submit:
            record = record_daily_execution(
                arguments,
                run_id=run_id,
                command="md_engine_gromacs_run",
                target=str(plan["target"]),
                status=status,
                job_id=job_id,
                execution_mode=mode.value,
            )
        else:
            record = authorization_record_execution(
                {**record_arguments, "status": status, "job_id": job_id}
            )
    except Exception as exc:
        record = {"status": "failed", "error": type(exc).__name__}
    return md_engine_boundary_payload(
        {
            "status": status,
            "operation": operation,
            "run_id": run_id,
            "plan": plan,
            "job_id": job_id,
            "execution_record": record,
            "retry_permitted": False,
            "authorization": authorization,
            "execution": execution,
            "submission_performed": status == "submitted",
            "collection_performed": False,
            "blockers": blockers,
            "scientific_warnings": _gromacs_scientific_warnings(),
        },
        evidence_ceiling="developer_tool_md_gromacs_scheduler_submit_only",
    )


def _gromacs_assist_submit_blockers(arguments: JsonDict, plan: JsonDict) -> list[str]:
    """Keep ordinary exploratory scheduler submits strictly short and single-input."""

    blockers: list[str] = []
    tpr_path = arguments.get("tpr_path")
    if (
        not isinstance(tpr_path, str)
        or not tpr_path.strip()
        or Path(tpr_path.strip()).suffix.lower() != ".tpr"
    ):
        blockers.append("gromacs_assist_tpr_input_required")
    resources = arguments.get("resources")
    if resources is not None and not isinstance(resources, dict):
        blockers.append("gromacs_assist_resources_invalid")
        resources = {}
    resources = resources or {}
    if set(resources) - GROMACS_ASSIST_RESOURCE_KEYS:
        blockers.append("gromacs_assist_batch_or_array_control_forbidden")
    planned_resources = dict(plan.get("resources") or {})
    if planned_resources.get("nodes") != GROMACS_ASSIST_MAX_NODES:
        blockers.append("gromacs_assist_nodes_exceeded")
    if int(planned_resources.get("cpus_per_task") or 0) > GROMACS_ASSIST_MAX_CPUS:
        blockers.append("gromacs_assist_cpus_exceeded")
    walltime_seconds = int(planned_resources.get("walltime_seconds") or 0)
    if walltime_seconds <= 0 or walltime_seconds > GROMACS_ASSIST_MAX_WALLTIME_SECONDS:
        blockers.append("gromacs_assist_walltime_exceeded")
    return sorted(set(blockers))


def _gromacs_authorization(arguments: JsonDict, *, plan: JsonDict, operation: str) -> JsonDict:
    mode = _gromacs_execution_mode(arguments)
    remote_paths = [str(plan["remote_workdir"])]
    if operation != "analyze" or plan.get("analysis_kind") in {"msd", "rdf"}:
        remote_paths.append(str(plan["tpr_path"]))
    if plan.get("analysis_source_path"):
        remote_paths.append(str(plan["analysis_source_path"]))
    if plan.get("analysis_index_path"):
        remote_paths.append(str(plan["analysis_index_path"]))
    if plan.get("analysis_dir"):
        remote_paths.append(str(plan["analysis_dir"]))
    if arguments.get("project_lease_path") and arguments.get("project_operation"):
        return validate_project_lease_scope(
            arguments,
            target=str(plan["target"]),
            engine="md",
            operation=str(arguments["project_operation"]),
            remote_paths=remote_paths,
            resources=_gromacs_resource_scope(plan),
        )
    if mode in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE} and operation == "submit":
        return {
            "status": "not_required",
            "mode": mode.value,
            "reason": "bounded_single_input_exploration",
        }
    if mode in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE} and operation in {
        "collect",
        "analyze",
    }:
        return {
            "status": "not_required",
            "mode": mode.value,
            "reason": "bounded_read_only_exploration",
        }
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if not ticket_path:
        return {"status": "missing", "blockers": ["authorization_ticket_path_required"]}
    return validate_authorization_ticket_scope(
        ticket_path=ticket_path,
        command_candidates=[
            "md_engine_gromacs_run",
            operation,
            "gmx" if operation == "analyze" else "",
            str(plan.get("analysis_kind") or "") if operation == "analyze" else "",
            "sbatch" if operation == "submit" else "",
        ],
        target=str(plan["target"]),
        remote_paths=remote_paths,
        resources=_gromacs_resource_scope(plan),
        expected_artifacts=list(plan["artifact_names"]),
        require_exact_command=False,
        require_remote_namespace=operation in {"submit", "rerun", "cancel", "stage"},
    )


def _gromacs_status(arguments: JsonDict, *, plan: JsonDict, run_id: str) -> JsonDict:
    job_id = str(plan["job_id"])
    execution = run_remote_process(
        target=plan["target"],
        remote_command=quote_linux_args(
            ["sacct", "-j", job_id, "--format=JobID,State,ExitCode,Elapsed,NodeList", "-P", "-n"]
        ),
        timeout_seconds=plan["timeout_seconds"],
        tool_id="md-gromacs-status",
        side_effect_level="P3_remote_probe",
    )
    # A completed SSH query does not establish that the job has finished.
    jobs = parse_sacct_jobs(
        "JobID|State|ExitCode|Elapsed|NodeList\n" + str(execution.get("stdout") or "")
    )
    matching = [job for job in jobs if job.get("JobId") == job_id]
    state = str(matching[0].get("JobState") or "").split() if len(matching) == 1 else []
    raw_state = state[0].upper().rstrip("+") if state else ""
    lifecycle = {
        "PENDING": "pending",
        "CONFIGURING": "pending",
        "REQUEUED": "pending",
        "REQUEUE_HOLD": "pending",
        "RUNNING": "running",
        "COMPLETING": "running",
        "SUSPENDED": "running",
        "RESIZING": "running",
        "STAGE_OUT": "running",
        "COMPLETED": "completed",
        "CANCELLED": "cancelled",
        "PREEMPTED": "cancelled",
        "FAILED": "failed",
        "TIMEOUT": "failed",
        "NODE_FAIL": "failed",
        "OUT_OF_MEMORY": "failed",
        "BOOT_FAIL": "failed",
        "DEADLINE": "failed",
        "REVOKED": "failed",
    }.get(raw_state)
    if lifecycle == "completed" and matching[0].get("ExitCode") != "0:0":
        lifecycle = "failed" if matching[0].get("ExitCode") else None
    transport_ok = execution.get("status") == "completed"
    accounting_pending = transport_ok and not jobs
    if accounting_pending:
        # sacct may lag immediately after sbatch. Keep observing; never collect
        # on the strength of an empty, otherwise successful query.
        lifecycle = "waiting"
    status = "ok" if transport_ok and lifecycle else "BLOCK"
    failure_diagnosis = (
        _gromacs_failure_diagnosis(plan=plan, raw_state=raw_state, job_id=job_id)
        if transport_ok and lifecycle in {"failed", "cancelled"}
        else None
    )
    return md_engine_boundary_payload(
        {
            "status": status,
            "operation": "status",
            "run_id": run_id,
            "plan": plan,
            "job_id": job_id,
            "blockers": [] if status == "ok" else ["gromacs_scheduler_observation_incomplete"],
            "status_evidence_complete": transport_ok and bool(matching) and not accounting_pending,
            "scheduler_terminal_confirmed": transport_ok
            and lifecycle in {"completed", "failed", "cancelled"},
            "scheduler": {
                "status": lifecycle if transport_ok and lifecycle else "unknown",
                "job_id": job_id,
                "raw_state": raw_state,
                "observation_pending": accounting_pending,
                "job_exit_code": matching[0].get("ExitCode") if len(matching) == 1 else None,
                "stdout": execution.get("stdout", ""),
                "stderr": execution.get("stderr", ""),
                "exit_code": execution.get("exit_code"),
            },
            "execution": execution,
            **({"failure_diagnosis": failure_diagnosis} if failure_diagnosis else {}),
            "submission_performed": False,
            "collection_performed": False,
            "scientific_warnings": _gromacs_scientific_warnings(),
        },
        evidence_ceiling="developer_tool_md_gromacs_scheduler_observation_only",
    )


def _gromacs_failure_diagnosis(*, plan: JsonDict, raw_state: str, job_id: str) -> JsonDict:
    from chem_compute_md.failure_diagnosis import diagnose_gromacs_failure

    names = [f"{plan['deffnm']}{suffix}" for suffix in (".slurm.err", ".slurm.out", ".log")]
    rows = [{"name": name, "status": "unavailable"} for name in names]
    try:
        execution = run_remote_process(
            target=plan["target"],
            remote_command=build_remote_log_tail_command(
                workdir=plan["remote_workdir"],
                names=names,
                remote_root=plan.get("remote_root") or REMOTE_PROJECT_ROOT,
            ),
            timeout_seconds=min(plan["timeout_seconds"], 30),
            tool_id="md-gromacs-failure-logs",
            side_effect_level="P3_remote_probe",
        )
        if execution.get("status") == "completed" and execution.get("exit_code") == 0:
            rows = decode_remote_log_tails(str(execution.get("stdout") or ""), names=names)
    except (OSError, ValueError, RuntimeError):
        # Diagnosis is supplemental; never erase confirmed accounting evidence.
        pass
    observations = diagnose_gromacs_failure(
        raw_state=raw_state,
        logs={row["name"]: row["text"] for row in rows if row["status"] == "observed"},
    )
    return {
        "schema_version": "chem.compute.md.failure-diagnosis.v1",
        "job_id": job_id,
        "raw_state": raw_state,
        "log_binding": "task_directory_only",
        "logs": [{key: value for key, value in row.items() if key != "text"} for row in rows],
        "observations": observations,
        "retry_performed": False,
        "root_cause_confirmed": False,
    }


def _gromacs_collect(arguments: JsonDict, *, plan: JsonDict, run_id: str) -> JsonDict:
    authorization = _gromacs_authorization(arguments, plan=plan, operation="collect")
    if arguments.get("execute") is True and authorization.get("status") not in {
        "authorized",
        "not_required",
    }:
        return md_engine_boundary_payload(
            {
                "status": "BLOCK",
                "operation": "collect",
                "run_id": run_id,
                "plan": plan,
                "authorization": authorization,
                "blockers": list(authorization.get("blockers") or ["authorization_required"]),
                "submission_performed": False,
                "collection_performed": False,
            },
            evidence_ceiling="developer_tool_md_gromacs_boundary_only",
        )
    if arguments.get("execute") is not True:
        return md_engine_boundary_payload(
            {
                "status": "planned",
                "operation": "collect",
                "run_id": run_id,
                "plan": plan,
                "collection_required": True,
                "submission_performed": False,
                "collection_performed": False,
                "scientific_warnings": _gromacs_scientific_warnings(),
            },
            evidence_ceiling="developer_tool_md_gromacs_collection_plan_only",
        )
    lines = [
        "set -u",
        f"cd {quote_linux(str(plan['remote_workdir']))}",
        f"resolved_root=$(readlink -f -- {quote_linux(plan.get('remote_root') or REMOTE_PROJECT_ROOT)})",
        f"resolved_workdir=$(readlink -f -- {quote_linux(str(plan['remote_workdir']))})",
        'case "$resolved_workdir" in "$resolved_root"|"$resolved_root"/*) ;; *) exit 64 ;; esac',
    ]
    for name in plan["artifact_names"]:
        lines.append(
            "if [ -f "
            + quote_linux(name)
            + " ]; then sha256sum "
            + quote_linux(name)
            + "; else printf 'MISSING %s\\n' "
            + quote_linux(name)
            + "; fi"
        )
    project_record = _gromacs_project_log_arguments(arguments, plan=plan, run_id=run_id)
    if project_record is not None:
        started = _record_gromacs_project_event(
            arguments, plan=plan, run_id=run_id, event="started", status="started"
        )
        if started and started.get("status") != "ok":
            return md_engine_boundary_payload(
                {
                    "status": "BLOCK",
                    "operation": "collect",
                    "run_id": run_id,
                    "authorization": started,
                    "blockers": started.get("blockers") or ["execution_record_not_saved"],
                    "collection_performed": False,
                },
                evidence_ceiling="developer_tool_md_gromacs_boundary_only",
            )
    execution = run_remote_process(
        target=plan["target"],
        remote_command="bash -lc " + quote_linux("\n".join(lines)),
        timeout_seconds=plan["timeout_seconds"],
        tool_id="md-gromacs-collect",
        side_effect_level="P3_remote_read",
    )
    missing = [
        line.split(" ", 1)[1]
        for line in str(execution.get("stdout") or "").splitlines()
        if line.startswith("MISSING ")
    ]
    present = _parse_gromacs_artifact_manifest(
        str(execution.get("stdout") or ""),
        remote_workdir=str(plan.get("analysis_dir") or plan["remote_workdir"]),
    )
    status = "BLOCK" if missing else ("ok" if execution.get("status") == "completed" else "failed")
    if project_record is not None:
        _record_gromacs_project_event(
            arguments,
            plan=plan,
            run_id=run_id,
            event="completed" if status == "ok" else "failed",
            status=status,
            result_summary=status,
        )
    return md_engine_boundary_payload(
        {
            "status": status,
            "operation": "collect",
            "run_id": run_id,
            "plan": plan,
            "authorization": authorization,
            "artifact_manifest": {
                "stdout": execution.get("stdout", ""),
                "missing": missing,
                "expected": list(plan["artifact_names"]),
                "present": present,
            },
            "execution": execution,
            "submission_performed": False,
            "collection_performed": status == "ok",
            "blockers": ["gromacs_expected_artifact_missing"] if missing else [],
            "scientific_warnings": _gromacs_scientific_warnings(),
        },
        evidence_ceiling="developer_tool_md_gromacs_artifact_manifest_only",
    )


def _gromacs_analyze(arguments: JsonDict, *, plan: JsonDict, run_id: str) -> JsonDict:
    """Run one bounded, engine-owned GROMACS analysis on the remote cluster."""

    authorization = _gromacs_authorization(arguments, plan=plan, operation="analyze")
    if arguments.get("execute") is not True:
        return md_engine_boundary_payload(
            {
                "status": "planned",
                "operation": "analyze",
                "run_id": run_id,
                "plan": plan,
                "authorization": authorization,
                "analysis_required": True,
                "analysis_performed": False,
                "collection_performed": False,
                "scientific_warnings": _gromacs_scientific_warnings(),
            },
            evidence_ceiling="developer_tool_md_gromacs_analysis_plan_only",
        )
    if authorization.get("status") not in {"authorized", "not_required"}:
        return md_engine_boundary_payload(
            {
                "status": "BLOCK",
                "operation": "analyze",
                "run_id": run_id,
                "plan": plan,
                "authorization": authorization,
                "blockers": list(authorization.get("blockers") or ["authorization_required"]),
                "analysis_performed": False,
                "collection_performed": False,
                "scientific_warnings": _gromacs_scientific_warnings(),
            },
            evidence_ceiling="developer_tool_md_gromacs_analysis_boundary_only",
        )

    command = _gromacs_analysis_command(plan)
    project_record = _gromacs_project_log_arguments(arguments, plan=plan, run_id=run_id)
    if project_record is not None:
        started = _record_gromacs_project_event(
            arguments, plan=plan, run_id=run_id, event="started", status="started"
        )
        if started and started.get("status") != "ok":
            return md_engine_boundary_payload(
                {
                    "status": "BLOCK",
                    "operation": "analyze",
                    "run_id": run_id,
                    "authorization": started,
                    "blockers": started.get("blockers") or ["execution_record_not_saved"],
                    "analysis_performed": False,
                },
                evidence_ceiling="developer_tool_md_gromacs_boundary_only",
            )
    execution = run_remote_process(
        target=plan["target"],
        remote_command=command,
        timeout_seconds=plan["timeout_seconds"],
        tool_id="md-gromacs-analyze",
        side_effect_level="P4_remote_file_write",
    )
    output_name = str(plan["analysis_output_name"])
    versions = re.findall(
        r"^CHEM_MD_MSD_VERSION (.*)$", str(execution.get("stdout") or ""), re.MULTILINE
    )
    msd_version = versions[0].strip() if len(versions) == 1 else ""
    msd_version_ok = plan["analysis_kind"] != "msd" or supported_gromacs_msd_version(msd_version)
    present = _parse_gromacs_artifact_manifest(
        str(execution.get("stdout") or ""),
        remote_workdir=str(plan.get("analysis_dir") or plan["remote_workdir"]),
    )
    missing = [
        line.split(" ", 1)[1]
        for line in str(execution.get("stdout") or "").splitlines()
        if line.startswith("MISSING ")
    ]
    completed = (
        execution.get("status") == "completed"
        and msd_version_ok
        and not missing
        and any(item.get("name") == output_name for item in present)
    )
    input_identity = _gromacs_analysis_input_identity(str(execution.get("stdout") or ""), plan=plan)
    blockers = [] if completed else ["gromacs_analysis_output_missing"]
    if not input_identity:
        completed = False
        blockers.append("gromacs_analysis_input_identity_unverified")
    if not msd_version_ok:
        blockers = ["gromacs_msd_requires_stable_2025_or_newer"]
    status = "ok" if completed else "failed"
    if project_record is not None:
        _record_gromacs_project_event(
            arguments,
            plan=plan,
            run_id=run_id,
            event="completed" if status == "ok" else "failed",
            status=status,
            result_summary=status,
        )
    analysis_kind = str(plan.get("analysis_kind") or "")
    energy_window = (
        {field: plan[field] for field in ("analysis_start_ps", "analysis_end_ps") if field in plan}
        if analysis_kind == "energy"
        else {}
    )
    observations = {
        "analysis_kind": analysis_kind,
        **energy_window,
        **({"gromacs_version": msd_version} if analysis_kind == "msd" else {}),
        "source_path": plan.get("analysis_source_path"),
        "output_path": posixpath.join(
            str(plan.get("analysis_dir") or plan["remote_workdir"]), output_name
        ),
        "selection": plan.get("analysis_selection"),
        "analysis_input_identity": input_identity if completed else {},
        "parser_parameters": {
            "analysis_kind": analysis_kind,
            "selection": plan.get("analysis_selection"),
            **energy_window,
            **(
                {"runtime_prefix": plan["runtime_prefix"], "executable": plan["executable"]}
                if plan.get("runtime_prefix")
                else {}
            ),
            "input_files": {
                role: posixpath.relpath(str(path), str(plan["remote_workdir"]))
                for role, path in {
                    "source": plan.get("analysis_source_path"),
                    "tpr": plan.get("tpr_path") if analysis_kind in {"msd", "rdf"} else None,
                    "index": plan.get("analysis_index_path"),
                }.items()
                if path
            },
            **({"rdf_parameters": plan["rdf_parameters"]} if analysis_kind == "rdf" else {}),
            **(
                {"msd_parameters": plan["msd_parameters"], "gromacs_version": msd_version}
                if analysis_kind == "msd"
                else {}
            ),
        },
        **({"rdf_parameters": plan["rdf_parameters"]} if analysis_kind == "rdf" else {}),
        **({"msd_parameters": plan["msd_parameters"]} if analysis_kind == "msd" else {}),
        "observations": ([f"{analysis_kind}_xvg_generated"]) if completed else [],
        "scientific_interpretation": (
            "GROMACS 已生成三维周期原子对 RDF, 使用球壳体积和所选粒子密度归一化; 需核对原子组、分析窗口、盒长与均匀体系假设, 尚未评估统计收敛。"
            if completed and analysis_kind == "rdf"
            else "GROMACS 已生成三维原子均方位移; 拟合使用相对参考起点的滞后时间, 不代表线性扩散区间已验证。软件两半拟合差不是置信区间, 短轨迹不授予扩散或采样资格。"
            if completed and analysis_kind == "msd"
            else "GROMACS 已生成分析表; 该文件还不代表统计收敛、单位/PBC 校验或可发布扩散结论。"
            if completed
            else "未生成可用的分析文件。"
        ),
    }
    return md_engine_boundary_payload(
        {
            "status": status,
            "operation": "analyze",
            "run_id": run_id,
            "plan": plan,
            "authorization": authorization,
            "artifact_manifest": {
                "stdout": execution.get("stdout", ""),
                "missing": missing,
                "expected": [output_name],
                "present": present,
            },
            "analysis_result": observations,
            "execution": execution,
            "analysis_performed": completed,
            "retry_permitted": completed,
            "collection_performed": False,
            "blockers": blockers,
            "scientific_warnings": _gromacs_scientific_warnings(),
        },
        evidence_ceiling="developer_tool_md_gromacs_analysis_artifact_only",
    )


def md_engine_lammps_remote_smoke(arguments: JsonDict) -> JsonDict:
    return remote_engine_probe(
        arguments, default_module="LAMMPS/2Jul2021", default_executable="lmp"
    )


def md_engine_cp2k_remote_smoke(arguments: JsonDict) -> JsonDict:
    return remote_engine_probe(
        arguments, default_module="CP2K/8.2-toolchain", default_executable="cp2k.psmp"
    )


def remote_engine_probe(
    arguments: JsonDict, *, default_module: str, default_executable: str
) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    module = optional_string(arguments.get("module")) or default_module
    executable = optional_string(arguments.get("executable")) or default_executable
    command = "\n".join(
        [
            "set -e",
            f"module load {quote_linux(module)} >/dev/null 2>&1 || true",
            f"command -v {quote_linux(executable)}",
        ]
    )
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=executable,
        side_effect_level="P3_remote_probe",
    )
    return md_engine_boundary_payload(
        result, evidence_ceiling="developer_tool_md_remote_probe_only"
    )


def md_engine_boundary_payload(
    payload: JsonDict, *, evidence_ceiling: str = "developer_tool_md_engine_probe_only"
) -> JsonDict:
    result = dict(payload)
    result.setdefault("evidence_ceiling", evidence_ceiling)
    result.setdefault("qualification_boundary", "MD engine availability probe only")
    result["can_promote_to_success"] = False
    result["can_promote_to_claim_evidence"] = False
    result["publication_ready"] = False
    result.setdefault("blockers", [])
    return result
