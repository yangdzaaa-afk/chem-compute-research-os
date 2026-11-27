from __future__ import annotations

import math
import posixpath
import re
import tempfile
import uuid
from pathlib import Path, PurePosixPath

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
    REMOTE_DEFAULT_TARGET,
    REMOTE_PROJECT_ROOT,
    JsonDict,
    ToolSpec,
    normalize_remote_target,
    object_schema,
    optional_string,
    quote_linux,
    quote_linux_args,
    read_audit_text,
    remote_read_path_blocker,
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


GROMACS_MAX_NODES = 4
GROMACS_MAX_CPUS = 256
GROMACS_MAX_WALLTIME_SECONDS = 7 * 24 * 60 * 60
GROMACS_ASSIST_MAX_NODES = 1
GROMACS_ASSIST_MAX_CPUS = 16
GROMACS_ASSIST_MAX_WALLTIME_SECONDS = 30 * 60
GROMACS_ASSIST_RESOURCE_KEYS = frozenset(
    {"nodes", "cpus_per_task", "cpus", "ntasks", "mem", "walltime", "partition"}
)
GROMACS_DEFAULT_ARTIFACTS = ("{deffnm}.log", "{deffnm}.edr", "{deffnm}.xtc", "{deffnm}.gro")
GROMACS_ANALYSIS_KINDS = {"energy", "msd", "rdf"}
GROMACS_ANALYSIS_SOURCE_SUFFIXES = {
    "energy": frozenset({".edr"}),
    "msd": frozenset({".xtc", ".trr"}),
    "rdf": frozenset({".xtc", ".trr", ".tng"}),
}
_SAFE_BASENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,119}$")
_SAFE_MODULE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]*(?:/[A-Za-z0-9][A-Za-z0-9_.+-]*)*$")
_JOB_ID_RE = re.compile(r"^[0-9]+(?:_[0-9]+)?$")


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
    if started.get("status") != "ok":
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


def _declared_ssh_hosts() -> set[str]:
    """Concrete (non-wildcard) Host aliases from the user's SSH config."""

    config = Path.home() / ".ssh" / "config"
    hosts: set[str] = set()
    try:
        lines = config.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return hosts
    for line in lines:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0].lower() == "host":
            hosts.update(h for h in parts[1:] if not any(c in h for c in "*?!"))
    return hosts


def _gromacs_run_plan(arguments: JsonDict, *, run_id: str) -> tuple[JsonDict, list[str]]:
    operation = str(arguments.get("operation") or "").strip().lower()
    target = normalize_remote_target(optional_string(arguments.get("target")))
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    runtime_prefix = arguments.get("runtime_prefix")
    module = optional_string(arguments.get("module")) or (
        None if runtime_prefix is not None else "GROMACS/2022"
    )
    executable = optional_string(arguments.get("executable")) or (
        "gmx" if runtime_prefix is not None else "gmx_mpi"
    )
    requested_tpr_path = optional_string(arguments.get("tpr_path"))
    tpr_path = requested_tpr_path or "md.tpr"
    deffnm = optional_string(arguments.get("deffnm")) or "md"
    job_name = optional_string(arguments.get("job_name")) or deffnm
    blockers: list[str] = []
    raw_resources = arguments.get("resources")
    if raw_resources is not None and not isinstance(raw_resources, dict):
        blockers.append("gromacs_resources_invalid")
        raw_resources = {}
    resources = raw_resources or {}

    remote_root = optional_string(arguments.get("remote_root")) or REMOTE_PROJECT_ROOT
    # Known targets: the configured default, or a Host declared in ~/.ssh/config.
    if target != REMOTE_DEFAULT_TARGET and target not in _declared_ssh_hosts():
        blockers.append("remote_target_unknown")
    if not remote_workdir:
        blockers.append("remote_workdir_required")
        remote_workdir = "/"
    else:
        if _remote_path_has_control_characters(remote_workdir):
            blockers.append("gromacs_remote_workdir_invalid")
        path_blocker = remote_read_path_blocker(remote_workdir, remote_root=remote_root)
        if path_blocker:
            blockers.append(path_blocker)
    if runtime_prefix is not None:
        if operation != "analyze":
            blockers.append("gromacs_runtime_prefix_analysis_only")
        if module:
            blockers.append("gromacs_runtime_module_conflict")
        if (
            not isinstance(runtime_prefix, str)
            or not runtime_prefix.startswith("/")
            or runtime_prefix != runtime_prefix.strip()
            or _remote_path_has_control_characters(runtime_prefix)
            or ".." in runtime_prefix.split("/")
            or "\\" in runtime_prefix
        ):
            blockers.append("gromacs_runtime_prefix_invalid")
        else:
            path_blocker = remote_read_path_blocker(runtime_prefix, remote_root=remote_root)
            if path_blocker:
                blockers.append(path_blocker)
    if module and not _SAFE_MODULE_RE.fullmatch(module):
        blockers.append("gromacs_module_invalid")
    if not _SAFE_BASENAME_RE.fullmatch(executable):
        blockers.append("gromacs_executable_invalid")
    for name, value in (("deffnm", deffnm), ("job_name", job_name)):
        if not _SAFE_BASENAME_RE.fullmatch(value) or ".." in value:
            blockers.append(f"gromacs_{name}_invalid")

    resolved_tpr = _gromacs_remote_path(remote_workdir, tpr_path)
    if resolved_tpr is None:
        blockers.append("gromacs_tpr_path_invalid")
        resolved_tpr = remote_workdir

    expected_identity = arguments.get("expected_input_identity")
    expected_tpr_sha256 = None
    if expected_identity is not None:
        name = PurePosixPath(tpr_path).name
        if (not isinstance(expected_identity, dict) or set(expected_identity) != {name}
            or not isinstance(expected_identity.get(name), dict)
            or not re.fullmatch(r"[a-f0-9]{64}", str(expected_identity[name].get("sha256") or ""))):
            blockers.append("gromacs_prepared_input_identity_invalid")
        else:
            expected_tpr_sha256 = expected_identity[name]["sha256"]

    resource_plan, resource_blockers = _gromacs_resources(resources)
    blockers.extend(resource_blockers)
    artifact_names = [str(item) for item in arguments.get("artifact_names") or []]
    if not artifact_names:
        artifact_names = [item.format(deffnm=deffnm) for item in GROMACS_DEFAULT_ARTIFACTS]
    invalid_artifacts = [name for name in artifact_names if not _SAFE_BASENAME_RE.fullmatch(name)]
    if invalid_artifacts:
        blockers.append("gromacs_artifact_name_invalid")
        artifact_names = []

    job_id = optional_string(arguments.get("job_id"))
    if operation == "status" and (not job_id or not _JOB_ID_RE.fullmatch(job_id)):
        blockers.append("gromacs_job_id_required")
    if operation in {"submit", "collect"} and not requested_tpr_path:
        blockers.append("gromacs_tpr_path_required")

    analysis_kind = optional_string(arguments.get("analysis_kind"))
    analysis_source_path = optional_string(arguments.get("analysis_source_path"))
    analysis_output_name = optional_string(arguments.get("analysis_output_name"))
    analysis_selection = optional_string(arguments.get("analysis_selection"))
    analysis_index_path = optional_string(arguments.get("analysis_index_path"))
    resolved_analysis_source = None
    resolved_analysis_index = None
    rdf_parameters = None
    msd_parameters = None
    energy_window = {}
    if operation == "analyze":
        if analysis_kind not in GROMACS_ANALYSIS_KINDS:
            blockers.append("gromacs_analysis_kind_required")
        if not analysis_source_path:
            blockers.append("gromacs_analysis_source_required")
        else:
            resolved_analysis_source = _gromacs_remote_path(remote_workdir, analysis_source_path)
            if resolved_analysis_source is None:
                blockers.append("gromacs_analysis_source_invalid")
            elif (
                analysis_kind in GROMACS_ANALYSIS_SOURCE_SUFFIXES
                and Path(analysis_source_path).suffix.lower()
                not in GROMACS_ANALYSIS_SOURCE_SUFFIXES[analysis_kind]
            ):
                blockers.append("gromacs_analysis_source_type_invalid")
        if not analysis_output_name or not _SAFE_BASENAME_RE.fullmatch(analysis_output_name):
            blockers.append("gromacs_analysis_output_name_invalid")
        elif Path(analysis_output_name).suffix.lower() != ".xvg":
            blockers.append("gromacs_analysis_output_type_invalid")
        if not analysis_selection or _remote_path_has_control_characters(analysis_selection):
            blockers.append("gromacs_analysis_selection_invalid")
        if analysis_kind in {"msd", "rdf"} and not requested_tpr_path:
            blockers.append("gromacs_tpr_path_required")
        if analysis_kind == "energy":
            for field in ("analysis_start_ps", "analysis_end_ps"):
                if field not in arguments:
                    continue
                value = arguments[field]
                try:
                    valid = type(value) in (int, float) and math.isfinite(value)
                except OverflowError:
                    valid = False
                if not valid or value < 0 or (field == "analysis_end_ps" and value == 0):
                    blockers.append("gromacs_energy_time_window_invalid")
                else:
                    energy_window[field] = value
            if (
                len(energy_window) == 2
                and energy_window["analysis_end_ps"] <= energy_window["analysis_start_ps"]
            ):
                blockers.append("gromacs_energy_time_window_invalid")
        if analysis_kind == "msd":
            if not requested_tpr_path or Path(requested_tpr_path).suffix.lower() != ".tpr":
                blockers.append("gromacs_msd_tpr_required")
            try:
                msd_parameters = GromacsMsdParameters.model_validate(
                    {key: arguments.get(key) for key in GromacsMsdParameters.model_fields}
                ).observation()
            except ValueError:
                blockers.append("gromacs_msd_parameters_invalid")
        if analysis_kind == "rdf":
            if not requested_tpr_path or Path(requested_tpr_path).suffix.lower() != ".tpr":
                blockers.append("gromacs_rdf_tpr_required")
            try:
                rdf_parameters = GromacsRdfParameters.model_validate(
                    {key: arguments.get(key) for key in GromacsRdfParameters.model_fields}
                ).observation()
            except ValueError:
                blockers.append("gromacs_rdf_parameters_invalid")
        if analysis_index_path:
            if analysis_kind == "energy":
                blockers.append("gromacs_energy_index_not_supported")
            resolved_analysis_index = _gromacs_remote_path(remote_workdir, analysis_index_path)
            if resolved_analysis_index is None:
                blockers.append("gromacs_analysis_index_path_invalid")
        if resolved_analysis_source and analysis_output_name:
            resolved_output = posixpath.join(remote_workdir, analysis_output_name)
            if resolved_output == resolved_analysis_source:
                blockers.append("gromacs_analysis_output_overlaps_source")
        artifact_names = [analysis_output_name] if analysis_output_name else []

    analysis_dir = None
    if operation == "analyze" and remote_root:
        from chem_compute_core.project_runtime_ports import directory_path

        try:
            analysis_dir = str(directory_path(remote_root, arguments.get("analysis_dir")
                or f"analyses/{Path(remote_workdir).name}_{analysis_kind}_01", role="analyses", remote=True))
        except ValueError as exc:
            blockers.append(str(exc))
    plan = {
        "run_id": run_id,
        "operation": operation,
        "target": target,
        "remote_workdir": remote_workdir,
        "remote_root": remote_root,
        "tpr_path": resolved_tpr,
        "expected_tpr_sha256": expected_tpr_sha256,
        "deffnm": deffnm,
        "job_name": job_name,
        "module": module,
        "executable": executable,
        **({"runtime_prefix": runtime_prefix} if runtime_prefix is not None else {}),
        "resources": resource_plan,
        "artifact_names": artifact_names,
        "job_id": job_id,
        "timeout_seconds": int(arguments.get("timeout_seconds") or 120),
        "execution_location": "remote_cluster",
        "local_engine_installation_required": False,
        "analysis_kind": analysis_kind,
        "analysis_source_path": resolved_analysis_source,
        "analysis_output_name": analysis_output_name,
        "analysis_dir": analysis_dir,
        "analysis_selection": analysis_selection,
        "analysis_index_path": resolved_analysis_index,
        **energy_window,
        **({"rdf_parameters": rdf_parameters} if analysis_kind == "rdf" else {}),
        **({"msd_parameters": msd_parameters} if analysis_kind == "msd" else {}),
    }
    return plan, blockers


def _gromacs_remote_path(remote_workdir: str, value: str) -> str | None:
    raw = value.strip()
    if not raw or _remote_path_has_control_characters(raw) or "\\" in raw or ".." in raw.split("/"):
        return None
    if raw.startswith("/"):
        candidate = posixpath.normpath(raw)
    else:
        candidate = posixpath.normpath(posixpath.join(remote_workdir, raw))
    if not (candidate == remote_workdir or candidate.startswith(remote_workdir.rstrip("/") + "/")):
        return None
    return candidate


def _gromacs_resources(resources: JsonDict) -> tuple[JsonDict, list[str]]:
    blockers: list[str] = []
    nodes = _positive_resource(resources.get("nodes"), default=1)
    cpu_values = [
        _positive_resource(resources[key], default=1)
        for key in ("cpus_per_task", "cpus", "ntasks")
        if key in resources
    ]
    cpus = cpu_values[0] if cpu_values else 1
    if len(set(cpu_values)) > 1:
        blockers.append("gromacs_resource_cpus_conflicting")
    walltime = str(resources.get("walltime") or "00:10:00")
    seconds = _walltime_seconds(walltime)
    if nodes <= 0:
        blockers.append("gromacs_resource_nodes_invalid")
    elif nodes > GROMACS_MAX_NODES:
        blockers.append("gromacs_resource_nodes_exceeded")
    if cpus <= 0:
        blockers.append("gromacs_resource_cpus_invalid")
    elif cpus > GROMACS_MAX_CPUS:
        blockers.append("gromacs_resource_cpus_exceeded")
    if seconds <= 0:
        blockers.append("gromacs_walltime_invalid")
    elif seconds > GROMACS_MAX_WALLTIME_SECONDS:
        blockers.append("gromacs_resource_walltime_exceeded")
    partition = optional_string(resources.get("partition"))
    if partition and not _SAFE_BASENAME_RE.fullmatch(partition):
        blockers.append("gromacs_partition_invalid")
        partition = None
    memory = optional_string(resources.get("mem"))
    if memory and not re.fullmatch(r"[1-9]\d*[KMGT](?:B)?", memory, re.I):
        blockers.append("gromacs_memory_invalid")
    if memory:
        memory = memory.upper().removesuffix("B")
    return (
        {
            "nodes": nodes,
            "cpus_per_task": cpus,
            "walltime": walltime,
            "walltime_seconds": seconds,
            "partition": partition,
            **({"mem": memory} if memory else {}),
        },
        blockers,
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


def _positive_resource(value: object, *, default: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return 0
    if isinstance(value, str) and not value.strip().isdigit():
        return 0
    try:
        parsed = int(value)
    except ValueError:
        return 0
    return parsed if parsed > 0 else 0


def _walltime_seconds(value: str) -> int:
    parts = value.strip().split(":")
    if len(parts) not in {2, 3} or any(not part.isdigit() for part in parts):
        return 0
    numbers = [int(part) for part in parts]
    if len(numbers) == 2:
        hours, minutes = numbers
        seconds = 0
    else:
        hours, minutes, seconds = numbers
    if minutes >= 60 or seconds >= 60:
        return 0
    return hours * 3600 + minutes * 60 + seconds


def _gromacs_submit_command(plan: JsonDict) -> str:
    workdir = str(plan["remote_workdir"])
    tpr_path = str(plan["tpr_path"])
    resources = dict(plan["resources"])
    protected = [
        str(plan["deffnm"]) + suffix
        for suffix in (".log", ".edr", ".xtc", ".trr", ".gro", ".cpt", "_prev.cpt", ".tng")
    ]
    output_guard = [
        f"{{ test ! -e {quote_linux(name)} && test ! -L {quote_linux(name)}; }} || {{ echo EXISTING_OUTPUT >&2; exit 66; }}"
        for name in protected
    ]
    identity_guard = (
        [f"printf '%s  %s\\n' {quote_linux(plan['expected_tpr_sha256'])} {quote_linux(tpr_path)} | sha256sum --status -c - || {{ echo PREPARED_INPUT_CHANGED >&2; exit 67; }}"]
        if plan.get("expected_tpr_sha256") else []
    )
    path_guard = [
        f"resolved_root=$(readlink -f -- {quote_linux(plan.get('remote_root') or REMOTE_PROJECT_ROOT)})",
        f"resolved_workdir=$(readlink -f -- {quote_linux(workdir)})",
        'case "$resolved_workdir" in "$resolved_root"/*) ;; *) exit 64 ;; esac',
        f"resolved_tpr=$(readlink -f -- {quote_linux(tpr_path)})",
        'case "$resolved_tpr" in "$resolved_workdir"/*) ;; *) exit 64 ;; esac',
    ]
    script_lines = [
        "#!/usr/bin/env bash",
        f"#SBATCH --job-name={plan['job_name']}",
        f"#SBATCH --nodes={resources['nodes']}",
        f"#SBATCH --cpus-per-task={resources['cpus_per_task']}",
        f"#SBATCH --time={resources['walltime']}",
        f"#SBATCH --output={plan['deffnm']}.slurm.out",
        f"#SBATCH --error={plan['deffnm']}.slurm.err",
        "set -euo pipefail",
        *path_guard,
        f"cd -- {quote_linux(workdir)}",
        *output_guard,
        f"test ! -L {quote_linux(tpr_path)}",
        f"printf '%s  %s\\n' CHEM_TPR_SHA256_PLACEHOLDER {quote_linux(tpr_path)} | sha256sum --status -c -",
        f"module load {plan['module']}",
        f"test -s {quote_linux(tpr_path)}",
        f"{quote_linux(str(plan['executable']))} mdrun -s {quote_linux(tpr_path)} -deffnm {quote_linux(str(plan['deffnm']))}",
        "",
    ]
    if resources.get("partition"):
        script_lines.insert(3, f"#SBATCH --partition={resources['partition']}")
    if resources.get("mem"):
        script_lines.insert(3, f"#SBATCH --mem={resources['mem']}")
    script = "\n".join(script_lines)
    return "\n".join(
        [
            "set -euo pipefail",
            f"cd {quote_linux(workdir)}",
            *path_guard,
            f"test -s {quote_linux(tpr_path)}",
            f"test ! -L {quote_linux(tpr_path)}",
            *identity_guard,
            *output_guard,
            *[
                f"{{ test ! -e {quote_linux(str(plan['deffnm']) + suffix)} && test ! -L {quote_linux(str(plan['deffnm']) + suffix)}; }} || exit 66"
                for suffix in (".slurm.out", ".slurm.err")
            ],
            "mkdir -- .chem-compute-gromacs-submit.lock || { echo SUBMISSION_ALREADY_ATTEMPTED >&2; exit 65; }",
            f"expected_tpr_sha256=$(sha256sum -- {quote_linux(tpr_path)} | cut -d ' ' -f 1)",
            "script_path=$(mktemp --tmpdir=. .chem-compute-gromacs.XXXXXX.sbatch)",
            "trap 'rm -f -- \"$script_path\"' EXIT",
            "cat > \"$script_path\" <<'SBATCH_SCRIPT'",
            script,
            "SBATCH_SCRIPT",
            'sed -i "s/CHEM_TPR_SHA256_PLACEHOLDER/$expected_tpr_sha256/g" "$script_path"',
            f'job_id=$(sbatch --parsable --chdir={quote_linux(workdir)} "$script_path")',
            'printf "%s\\n" "$job_id" > .chem-compute-gromacs-submit.lock/job-id',
            'printf "JOB_ID=%s\\n" "$job_id"',
        ]
    )


def _gromacs_resource_scope(plan: JsonDict) -> JsonDict:
    resources = dict(plan.get("resources") or {})
    if resources.get("cpus_per_task") is not None:
        resources["ntasks"] = resources["cpus_per_task"]
    return resources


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
        "output_path": posixpath.join(str(plan.get("analysis_dir") or plan["remote_workdir"]), output_name),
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


def _gromacs_analysis_command(plan: JsonDict) -> str:
    workdir = str(plan["remote_workdir"])
    source = str(plan["analysis_source_path"])
    analysis_dir = str(plan.get("analysis_dir") or workdir)
    output = posixpath.join(analysis_dir, str(plan["analysis_output_name"]))
    executable = quote_linux(str(plan["executable"]))
    selection = quote_linux(str(plan["analysis_selection"]))
    index_path = plan.get("analysis_index_path")
    analysis_kind = str(plan["analysis_kind"])
    lines = [
        "set -euo pipefail",
        f"cd {quote_linux(workdir)}",
        f"resolved_root=$(readlink -f -- {quote_linux(plan.get('remote_root') or REMOTE_PROJECT_ROOT)})",
        f"resolved_workdir=$(readlink -f -- {quote_linux(workdir)})",
        'case "$resolved_workdir" in "$resolved_root"|"$resolved_root"/*) ;; *) exit 64 ;; esac',
        f"resolved_source=$(readlink -f -- {quote_linux(source)})",
        'case "$resolved_source" in "$resolved_workdir"/*) ;; *) exit 64 ;; esac',
        f"test -s {quote_linux(source)}",
        f"test ! -L {quote_linux(output)}",
        f"mkdir -p -- {quote_linux(analysis_dir)}",
        f"test \"$(readlink -f -- {quote_linux(analysis_dir)})\" = {quote_linux(analysis_dir)}",
        f"cd -- {quote_linux(analysis_dir)}",
        'analysis_temporary=$(mktemp -d /tmp/chem-gromacs-analysis.XXXXXXXX)',
        'trap \'rm -rf -- "$analysis_temporary"\' EXIT',
        'analysis_output="$analysis_temporary/result.xvg"',
    ]
    if plan.get("runtime_prefix"):
        lines.extend(
            [
                f"resolved_runtime=$(readlink -f -- {quote_linux(plan['runtime_prefix'])})",
                'test -d "$resolved_runtime"',
                'case "$resolved_runtime" in "$resolved_root"|"$resolved_root"/*) ;; *) exit 64 ;; esac',
                'resolved_bin=$(readlink -f -- "$resolved_runtime/bin")',
                'case "$resolved_bin" in "$resolved_runtime"/*) ;; *) exit 64 ;; esac',
                f'resolved_executable=$(readlink -f -- "$resolved_bin"/{executable})',
                'case "$resolved_executable" in "$resolved_runtime"/*) ;; *) exit 64 ;; esac',
                'test -f "$resolved_executable" && test -x "$resolved_executable"',
            ]
        )
        executable = '"$resolved_executable"'
    else:
        lines.append(f"module load {plan['module']}")
    if analysis_kind == "msd":
        lines.extend(
            [
                f"msd_version=$({executable} --version | awk '/^GROMACS version:/ {{print $3}}')",
                "printf 'CHEM_MD_MSD_VERSION %s\\n' \"$msd_version\"",
                'if ! [[ "$msd_version" =~ ^20[0-9]{2}(\\.[0-9]+)+(-conda_forge)?$ ]] || '
                "(( ${msd_version%%.*} < 2025 )); then "
                "echo 'MSD requires a stable GROMACS 2025+ release; older versions round frame times and have known lag-bin errors.' >&2; exit 66; fi",
            ]
        )
    if index_path:
        lines.extend(
            [
                f"resolved_index=$(readlink -f -- {quote_linux(str(index_path))})",
                'case "$resolved_index" in "$resolved_workdir"/*) ;; *) exit 64 ;; esac',
                f"test -s {quote_linux(str(index_path))}",
            ]
        )
    if analysis_kind in {"msd", "rdf"}:
        tpr = quote_linux(str(plan["tpr_path"]))
        lines.extend(
            [
                f"resolved_tpr=$(readlink -f -- {tpr})",
                'case "$resolved_tpr" in "$resolved_workdir"/*) ;; *) exit 64 ;; esac',
                f"test -s {tpr}",
            ]
        )
    if analysis_kind == "energy":
        command = (
            f"printf '%s\\n' {selection} | {executable} energy"
            ' -f "$resolved_source" -o "$analysis_output" -xvg xmgrace'
        )
        for flag, field in (("-b", "analysis_start_ps"), ("-e", "analysis_end_ps")):
            if field in plan:
                command += f" {flag} {plan[field]}"
    elif analysis_kind == "rdf":
        params = plan["rdf_parameters"]
        command = (
            f'{executable} rdf -f "$resolved_source"'
            ' -s "$resolved_tpr" -o "$analysis_output" -xvg xmgrace'
            f" -ref {quote_linux(GromacsRdfParameters.group_expression(params['analysis_reference']))}"
            f" -sel {quote_linux(GromacsRdfParameters.group_expression(params['analysis_selection']))}"
            f" -bin {params['rdf_bin_width_nm']} -rmax {params['rdf_max_radius_nm']}"
            f" -b {params['analysis_start_ps']} -e {params['analysis_end_ps']} -tu ps"
            " -norm rdf -selrpos atom -seltype atom -pbc -rmpbc -noxy -surf no -cut 0"
            + (" -excl" if params["rdf_use_exclusions"] else " -noexcl")
        )
        if index_path:
            command += ' -n "$resolved_index"'
    else:
        params = plan["msd_parameters"]
        command = (
            f'{executable} msd -f "$resolved_source" -s "$resolved_tpr"'
            ' -o "$analysis_output" -xvg xmgrace'
            f" -sel {quote_linux(GromacsRdfParameters.group_expression(params['analysis_selection']))}"
            f" -b {params['analysis_start_ps']} -e {params['analysis_end_ps']} -tu ps"
            f" -trestart {params['msd_restart_ps']} -maxtau {params['msd_max_lag_ps']}"
            f" -beginfit {params['msd_fit_start_ps']} -endfit {params['msd_fit_end_ps']}"
            " -selrpos atom -seltype atom -pbc -rmpbc -type unused -lateral unused"
        )
        if index_path:
            command += ' -n "$resolved_index"'
    inputs = {"source": source}
    if analysis_kind in {"msd", "rdf"}:
        inputs["tpr"] = str(plan["tpr_path"])
    if index_path:
        inputs["index"] = str(index_path)
    # Pin resolved paths, inspect metadata around each streaming hash and around
    # the analysis. This detects ordinary replacement/growth; it is not a lock
    # or an immutable snapshot and does not prove scheduler/job ownership.
    before_lines = []
    after_lines = []
    for role, path in inputs.items():
        resolved = f'"$resolved_{role}"'
        stamp = f"stat -Lc '%d:%i:%s:%y:%z' -- {resolved}"
        before_lines.extend(
            [
                f"{role}_stamp=$({stamp})",
                f"{role}_hash=$(sha256sum < {resolved})",
                f"{role}_hash=${{{role}_hash%% *}}",
                f'test "${role}_stamp" = "$({stamp})"',
                f"{role}_bytes=$(stat -Lc '%s' -- {resolved})",
                f'printf \'CHEM_MD_INPUT before {role} %s %s\\n\' "${role}_hash" "${role}_bytes"',
            ]
        )
        after_lines.extend(
            [
                f'test {resolved} = "$(readlink -f -- {quote_linux(path)})"',
                f'test "${role}_stamp" = "$({stamp})"',
                f"{role}_after_hash=$(sha256sum < {resolved})",
                f"{role}_after_hash=${{{role}_after_hash%% *}}",
                f'test "${role}_hash" = "${role}_after_hash"',
                f'test "${role}_stamp" = "$({stamp})"',
                f'printf \'CHEM_MD_INPUT after {role} %s %s\\n\' "${role}_after_hash" "${role}_bytes"',
            ]
        )
    lines.extend(before_lines)
    lines.extend(
        [
            command,
            *after_lines,
            f'if [ -e {quote_linux(output)} ]; then cmp -s -- "$analysis_output" {quote_linux(output)} || '
            "{ echo ANALYSIS_OUTPUT_CONTENT_CONFLICT >&2; exit 65; }; "
            f'else mv -n -- "$analysis_output" {quote_linux(output)}; fi',
            f"if [ -f {quote_linux(output)} ]; then sha256sum {quote_linux(str(plan['analysis_output_name']))}; else printf 'MISSING %s\\n' {quote_linux(str(plan['analysis_output_name']))}; fi",
        ]
    )
    return "bash -lc " + quote_linux("\n".join(lines))


def _gromacs_analysis_input_identity(stdout: str, *, plan: JsonDict) -> JsonDict:
    """Accept exactly one matching before/after identity for every actual input."""
    roles = {"source"}
    if plan.get("analysis_kind") in {"msd", "rdf"}:
        roles.add("tpr")
    if plan.get("analysis_index_path"):
        roles.add("index")
    observed: dict[tuple[str, str], JsonDict] = {}
    for line in stdout.splitlines():
        if not line.startswith("CHEM_MD_INPUT"):
            continue
        match = re.fullmatch(
            r"CHEM_MD_INPUT (before|after) (source|tpr|index) ([a-f0-9]{64}) ([0-9]{1,20})", line
        )
        if match is None:
            return {}
        phase, role, digest, size = match.groups()
        key = (phase, role)
        if role not in roles or key in observed or int(size) <= 0:
            return {}
        observed[key] = {"sha256": digest, "bytes": int(size)}
    if set(observed) != {(phase, role) for phase in ("before", "after") for role in roles}:
        return {}
    if any(observed["before", role] != observed["after", role] for role in roles):
        return {}
    return {role: observed["before", role] for role in sorted(roles)}


def _parse_gromacs_artifact_manifest(stdout: str, *, remote_workdir: str) -> list[JsonDict]:
    artifacts: list[JsonDict] = []
    for line in stdout.splitlines():
        fields = line.split(None, 1)
        if len(fields) != 2 or not re.fullmatch(r"[0-9a-fA-F]{64}", fields[0]):
            continue
        name = fields[1].strip()
        if not _SAFE_BASENAME_RE.fullmatch(name):
            continue
        artifacts.append(
            {
                "name": name,
                "remote_path": posixpath.join(remote_workdir, name),
                "remote_sha256": fields[0].lower(),
            }
        )
    return artifacts


def _parse_job_id(stdout: str) -> str | None:
    match = re.search(r"JOB_ID=([0-9]+(?:_[0-9]+)?)", stdout)
    return match.group(1) if match else None


def _remote_path_has_control_characters(value: str) -> bool:
    return any(ord(character) < 0x20 or ord(character) == 0x7F for character in value)


def _gromacs_scientific_warnings() -> list[str]:
    return [
        "trajectory_sampling_not_qualified",
        "thermodynamic_convergence_not_evaluated",
        "diffusion_or_other_observable_not_claim_ready",
    ]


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
