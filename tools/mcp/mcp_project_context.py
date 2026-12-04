"""Project identity, argument normalization and facade result projection."""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path, PurePosixPath

from chem_compute_core.execution_mode import active_execution_mode, configured_execution_mode
from chem_mcp_shared import JsonDict, remote_project_root_for_target
from mcp_operation_values import optional_string as optional_string
from mcp_profiles import PROJECT_FACADE_CONTRACT_VERSION as PROJECT_FACADE_CONTRACT_VERSION
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    resolve_project_root,
    validate_project_lease_scope,
)

_PROJECT_SCIENTIFIC_WARNING_CODES = frozenset(
    {
        "force_not_converged",
        "force_nonconverged",
        "energy_not_converged",
        "electronic_not_converged",
        "imaginary_frequency",
        "imaginary_frequencies",
        "imaginary_mode",
        "md_sampling_insufficient",
        "trajectory_sampling_not_qualified",
        "thermodynamic_convergence_not_evaluated",
        "diffusion_or_other_observable_not_claim_ready",
        "sampling_insufficient",
        "autocorrelation_insufficient",
        "uncertainty_high",
        "mlip_extrapolation",
        "mlip_out_of_domain",
        "structure_distance_risk",
        "structure_distance_warning",
        "gaussian_normal_termination_missing",
        "gaussian_error_termination",
        "gaussian_failure_marker",
        "gaussian_imaginary_frequencies",
        "gaussian_thermochemistry_unavailable",
        "gaussian_thermochemistry_incomplete",
        "gaussian_route_metadata_missing",
        "gaussian_parser_warning",
        "vasp_output_incomplete",
        "vasp_output_missing",
        "vasp_parser_warning",
        "vasp_not_converged",
        "vasp_electronic_not_converged",
        "vasp_runtime_error",
        "vasp_contcar_missing",
        "vasp_energy_missing",
        "vasp_force_missing",
        "vasp_vasprun_missing",
    }
)


_PROJECT_FACADE_REFERENCE_FIELDS = (
    "system_asset_ref",
    "topology_ref",
    "coordinate_ref",
    "force_field_ref",
    "box_ref",
    "backend_profile_ref",
    "trajectory_ref",
    "weight_ref",
)


_PROJECT_FACADE_READ_ONLY_SOURCE_FIELDS = frozenset(
    {
        *_PROJECT_FACADE_REFERENCE_FIELDS,
        "analysis_index_path",
        "analysis_source_path",
        "log_path",
        "poscar_path",
        "potcar_root",
        "structure_path",
        "vasp_output_dir",
    }
)


_PROJECT_FACADE_PATH_SUFFIXES = frozenset(
    {".cif", ".dcd", ".gro", ".json", ".pdb", ".pt", ".pth", ".psf", ".top", ".yaml", ".yml"}
)


def _project_facade_is_logical_reference(value: str) -> bool:
    """Keep typed artifact refs opaque while treating filesystem paths locally."""

    if re.match(r"^[A-Za-z]:[\\/]", value):
        return False
    return re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", value) is not None


def _project_facade_reference_is_path(field: str, value: str) -> bool:
    if _project_facade_is_logical_reference(value):
        return False
    return (
        value.startswith((".", "/", "\\"))
        or "/" in value
        or "\\" in value
        or Path(value).suffix.lower() in _PROJECT_FACADE_PATH_SUFFIXES
    )


def _project_facade_project_and_task(
    arguments: JsonDict,
) -> tuple[Path | None, str | None, Path | None, JsonDict | None]:
    """Resolve the user-facing project identity from the request or current workspace."""

    project_value = (
        optional_string(arguments.get("project_root"))
        or optional_string(os.environ.get("CHEM_COMPUTE_PROJECT_ROOT"))
        or str(Path.cwd())
    )
    task_id = optional_string(arguments.get("task_id")) or optional_string(arguments.get("task"))
    if not task_id:
        return (
            None,
            None,
            None,
            {
                "status": "blocked",
                "blockers": ["task_id_required"],
                "message": "请提供这个计算项目中的任务名称。",
            },
        )
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", task_id):
        return (
            None,
            task_id,
            None,
            {
                "status": "blocked",
                "blockers": ["task_id_invalid"],
                "message": "任务名称只能包含字母、数字、点、下划线和短横线, 且不能包含路径分隔符。",
            },
        )
    try:
        project_root = resolve_project_root(project_value)
    except AuthorizationTicketRootPolicyError as exc:
        return (
            None,
            task_id,
            None,
            {
                "status": "blocked",
                "blockers": [str(getattr(exc, "code", "project_root_invalid"))],
                "message": str(exc),
            },
        )
    workdir_value = optional_string(arguments.get("workdir"))
    if workdir_value:
        workdir = Path(workdir_value).expanduser()
        if ".." in workdir.parts:
            return (
                project_root,
                task_id,
                workdir,
                {
                    "status": "blocked",
                    "blockers": ["workdir_parent_traversal_forbidden"],
                    "message": "任务目录不能包含父目录遍历。",
                },
            )
        if not workdir.is_absolute():
            workdir = project_root / workdir
    else:
        from project_layout import allocate_run

        workdir = Path(allocate_run({**arguments, "project_root": str(project_root),
                                    "task_id": task_id}, persist=False)["local"])
    workdir = workdir.resolve(strict=False)
    if not workdir.is_relative_to(project_root):
        return (
            project_root,
            task_id,
            workdir,
            {
                "status": "blocked",
                "blockers": ["workdir_outside_project"],
                "message": "任务目录必须位于当前项目目录内, 不能越界写入其他项目。",
            },
        )
    return project_root, task_id, workdir, None


def _project_facade_resolve_local_path(
    value: object,
    *,
    project_root: Path,
    field: str,
    allow_external_source: bool = False,
) -> tuple[Path | None, JsonDict | None]:
    """Resolve a project path or an explicitly selected read-only source."""

    text = optional_string(value)
    if not text:
        return None, None
    if os.name == "nt" and text.startswith("/") and not Path(text).is_absolute():
        return None, {
            "status": "blocked",
            "blockers": [f"{field}_posix_path_forbidden"],
            "message": f"{field} 不能把远端 POSIX 绝对路径当作本机 Windows 路径。",
        }
    path = Path(text).expanduser()
    if ".." in path.parts:
        return None, {
            "status": "blocked",
            "blockers": [f"{field}_parent_traversal_forbidden"],
            "message": f"{field} 不能包含父目录遍历。",
        }
    if not path.is_absolute():
        path = project_root / path
    if path.is_relative_to(project_root) and "回收站" in path.relative_to(project_root).parts:
        return None, {"status": "blocked", "blockers": ["recycled_material_not_an_input"]}
    path = path.resolve(strict=False)
    if path.is_relative_to(project_root) and "回收站" in path.relative_to(project_root).parts:
        return None, {"status": "blocked", "blockers": ["recycled_material_not_an_input"]}
    if not path.is_relative_to(project_root) and not allow_external_source:
        return None, {
            "status": "blocked",
            "blockers": [f"{field}_outside_project"],
            "message": f"{field} 的写入或项目产物路径必须位于当前项目目录内。",
        }
    if field in {"local_dir", "local_bundle_dir"}:
        from project_layout import OBSERVATION_DIRECTORY, directory_path

        try:
            if path != OBSERVATION_DIRECTORY.get():
                directory_path(project_root, path)
                allowed = {"03_计算"} if field == "local_bundle_dir" else {"03_计算", "04_分析"}
                if path.relative_to(project_root).parts[0] not in allowed:
                    raise ValueError("layout_directory_role_invalid")
        except ValueError as exc:
            return None, {"status": "blocked", "blockers": [str(exc)]}
    return path, None


def _project_facade_normalize_local_arguments(
    arguments: JsonDict,
    *,
    project_root: Path,
    backend: str,
) -> tuple[JsonDict, JsonDict | None]:
    """Normalize local input paths while leaving remote POSIX paths untouched."""

    normalized = dict(arguments)
    path_fields = (
        "manifest_path",
        "structure_path",
        "campaign_root",
        "local_dir",
        "local_bundle_dir",
        "remote_workdir",
        "analysis_source_path",
        "analysis_index_path",
        "log_path",
        "vasp_output_dir",
        *_PROJECT_FACADE_REFERENCE_FIELDS,
    )
    remote_path_fields = (
        frozenset(
            {
                "campaign_root",
                "remote_workdir",
                "analysis_source_path",
                "analysis_index_path",
                "log_path",
            }
        )
        if backend != "local"
        else frozenset()
    )

    def normalize_fields(
        values: object,
        fields: tuple[str, ...],
        *,
        remote_fields: frozenset[str] = frozenset(),
    ) -> tuple[dict[str, object] | None, JsonDict | None]:
        if not isinstance(values, dict):
            return None, None
        result = dict(values)
        for field in fields:
            value = optional_string(result.get(field))
            if (
                field in _PROJECT_FACADE_REFERENCE_FIELDS
                and value
                and not _project_facade_reference_is_path(field, value)
            ):
                continue
            if field == "manifest_path" and backend != "local" and value and value.startswith("/"):
                if "\\" in value:
                    return None, {
                        "status": "blocked",
                        "blockers": [f"{field}_posix_path_forbidden"],
                        "message": f"{field} 的远端 POSIX 路径不能包含反斜杠。",
                    }
                if ".." in PurePosixPath(value).parts:
                    return None, {
                        "status": "blocked",
                        "blockers": [f"{field}_parent_traversal_forbidden"],
                        "message": f"{field} 不能包含父目录遍历。",
                    }
                continue
            if field in remote_fields:
                if value and "\\" in value:
                    return None, {
                        "status": "blocked",
                        "blockers": [f"{field}_posix_path_forbidden"],
                        "message": f"{field} 必须是没有反斜杠的远端 POSIX 路径。",
                    }
                if value and ".." in PurePosixPath(value).parts:
                    return None, {
                        "status": "blocked",
                        "blockers": [f"{field}_parent_traversal_forbidden"],
                        "message": f"{field} 不能包含父目录遍历。",
                    }
                if field in {"remote_workdir", "campaign_root"}:
                    if value and not PurePosixPath(value).is_absolute():
                        return None, {
                            "status": "blocked",
                            "blockers": [f"{field}_absolute_required"],
                            "message": f"{field} 必须是绝对远端 POSIX 路径。",
                        }
                    continue
                if value and value.startswith("/"):
                    if "\\" in value:
                        return None, {
                            "status": "blocked",
                            "blockers": [f"{field}_posix_path_forbidden"],
                            "message": f"{field} 的远端 POSIX 路径不能包含反斜杠。",
                        }
                    if ".." in PurePosixPath(value).parts:
                        return None, {
                            "status": "blocked",
                            "blockers": [f"{field}_parent_traversal_forbidden"],
                            "message": f"{field} 不能包含父目录遍历。",
                        }
                    continue
                if field in {"analysis_source_path", "analysis_index_path"}:
                    continue
            path, error = _project_facade_resolve_local_path(
                result.get(field),
                project_root=project_root,
                field=field,
                allow_external_source=field in _PROJECT_FACADE_READ_ONLY_SOURCE_FIELDS,
            )
            if error is not None:
                return None, error
            if path is not None:
                result[field] = str(path)
        return result, None

    top_level, error = normalize_fields(normalized, path_fields, remote_fields=remote_path_fields)
    if error is not None:
        return normalized, error
    if top_level is not None:
        normalized = top_level

    nested_path_fields = {
        "preflight_arguments": (*path_fields, "potcar_path", "potcar_root"),
        "submit_arguments": path_fields,
        "collect_arguments": path_fields,
        "analyze_arguments": path_fields,
        "input_bundle_arguments": ("poscar_path", "potcar_path", "potcar_root", "structure_path"),
        "materialize_arguments": ("manifest_path", "local_bundle_dir"),
    }
    for nested_key, fields in nested_path_fields.items():
        nested, error = normalize_fields(
            normalized.get(nested_key),
            fields,
            remote_fields=(
                remote_path_fields
                if nested_key
                in {
                    "preflight_arguments",
                    "submit_arguments",
                    "collect_arguments",
                    "analyze_arguments",
                }
                else frozenset()
            ),
        )
        if error is not None:
            return normalized, error
        if nested is not None:
            normalized[nested_key] = nested
    return normalized, None


def _project_facade_remote_ml_manifest_error(
    arguments: JsonDict,
    *,
    backend: str,
    action: str,
) -> JsonDict | None:
    """Reject ambiguous manifest paths before remote ML calls."""

    if str(backend).lower() == "local":
        return None
    manifest_value: object = arguments.get("manifest_path")
    nested_key = f"{action}_arguments"
    if action in {"submit", "collect"} and isinstance(arguments.get(nested_key), dict):
        nested = arguments[nested_key]
        if "manifest_path" in nested:
            manifest_value = nested["manifest_path"]
    manifest_path = optional_string(manifest_value)
    if not manifest_path:
        return None
    if "\\" in manifest_path:
        return {
            "status": "blocked",
            "blockers": ["manifest_path_posix_path_forbidden"],
            "message": "远端 ML manifest_path 必须使用不含反斜杠的 POSIX 路径。",
        }
    pure_path = PurePosixPath(manifest_path)
    if ".." in pure_path.parts:
        return {
            "status": "blocked",
            "blockers": ["manifest_path_parent_traversal_forbidden"],
            "message": "远端 ML manifest_path 不能包含父目录遍历。",
        }
    if not pure_path.is_absolute():
        return {
            "status": "blocked",
            "blockers": ["manifest_path_absolute_required"],
            "message": "远端 ML manifest_path 必须是绝对 POSIX 路径。",
        }
    return None


def _project_facade_nested_arguments(
    arguments: JsonDict,
    *,
    key: str,
    task_id: str,
) -> JsonDict:
    """Merge user-friendly parameter/resource aliases into target arguments."""

    nested = dict(arguments.get(key) or {}) if isinstance(arguments.get(key), dict) else {}
    # Preserve user-facing aliases in the delegated payload. Dropping them at
    # this boundary makes a request look accepted while losing its inputs.
    for field in ("parameters", "resources", "task_id"):
        if field in arguments and field not in nested:
            nested[field] = arguments[field]
    top_resources = arguments.get("resources")
    nested_resources = nested.get("resources")
    if isinstance(top_resources, dict) and isinstance(nested_resources, dict):
        # Keep an explicitly selected walltime when a nested lifecycle payload
        # carries only the remaining scheduler fields. Other nested resource
        # values retain their existing override semantics.
        for field in ("walltime", "walltime_seconds", "walltime_minutes", "time_limit_minutes"):
            if field in top_resources and field not in nested_resources:
                nested_resources[field] = top_resources[field]
    # The facade owns the project task identity.  A nested payload may carry
    # engine-specific values, but it must not redirect the lifecycle record to
    # another task.
    nested["task_id"] = task_id
    nested.setdefault("logical_task_id", arguments.get("logical_task_id") or task_id)
    return nested


def _project_facade_compose_arguments(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
    nested_key: str | None = None,
) -> tuple[JsonDict, JsonDict | None]:
    """Compose facade input without allowing nested values to override context."""

    normalized, error = _project_facade_normalize_local_arguments(
        arguments,
        project_root=project_root,
        backend=backend,
    )
    if error is not None:
        return normalized, error
    composed = dict(normalized)
    # Establish the facade-owned lifecycle context before merging any nested
    # payload so nested values cannot replace the resolved project identity.
    composed["project_root"] = str(project_root)
    composed["workdir"] = str(workdir)
    composed["backend"] = backend
    composed["task_id"] = task_id
    composed["logical_task_id"] = optional_string(normalized.get("logical_task_id")) or task_id
    if backend != "local" and not optional_string(composed.get("remote_root")):
        configured_root, _root_error = remote_project_root_for_target(
            optional_string(composed.get("target")),
        )
        if configured_root:
            # Keep a caller-supplied root authoritative.  This fallback only
            # fills the per-call context when a target mapping supplies one.
            composed["remote_root"] = configured_root
    if nested_key:
        nested_values = _project_facade_nested_arguments(
            normalized,
            key=nested_key,
            task_id=task_id,
        )
        # Nested payloads may override scientific/resource aliases, while
        # lifecycle context stays bound to the facade-selected project/task.
        for key, value in nested_values.items():
            if key in _LIFECYCLE_PROTECTED_CONTEXT_FIELDS and key in composed:
                continue
            composed[key] = value
        nested_payload = dict(normalized.get(nested_key) or {})
        for field in ("parameters", "resources", "task_id", "logical_task_id"):
            if field in nested_values:
                nested_payload[field] = nested_values[field]
        for field in _LIFECYCLE_PROTECTED_CONTEXT_FIELDS:
            if field in composed and composed[field] is not None:
                nested_payload[field] = composed[field]
        composed[nested_key] = nested_payload
    return composed, None


def _project_facade_remote_lease_block(
    arguments: JsonDict,
    *,
    project_root: Path,
    engine: str,
    operation: str,
    remote_paths: list[str],
) -> JsonDict | None:
    """Require a real project lease only at a remote mutating boundary."""

    if str(arguments.get("backend") or "remote").lower() == "local":
        return None
    if operation == "collect" and arguments.get("dry_run") is True:
        return None
    if arguments.get("execute") is not True:
        return None
    checked = validate_project_lease_scope(
        {**arguments, "project_root": str(project_root)},
        target=optional_string(arguments.get("target")),
        engine=engine,
        operation=operation,
        remote_paths=remote_paths,
        resources=dict(arguments.get("resources") or {}),
    )
    if checked.get("status") == "authorized":
        return None
    return {
        "status": "blocked",
        "blockers": list(checked.get("blockers") or ["project_lease_required"]),
        "message": (
            "首次远端写入前请为本项目设置一次远端范围。后续 MCP 会自动复用。每次调用无需填写内部票据。"
        ),
        "authorization": checked,
    }


def _project_facade_dry_run(arguments: JsonDict) -> bool:
    """Keep explicit dry-run requests while deriving the default from execute."""

    if arguments.get("dry_run") is not None:
        return bool(arguments["dry_run"])
    return arguments.get("execute") is not True


def _project_facade_result_payload(delegated: JsonDict) -> JsonDict:
    result = delegated.get("result")
    return result if isinstance(result, dict) else {}


def _project_facade_delegated_blocked(delegated: JsonDict) -> bool:
    result = _project_facade_result_payload(delegated)
    status = str(delegated.get("status") or result.get("status") or "").lower()
    return delegated.get("call_status") not in {None, "ok"} or status in {
        "block",
        "blocked",
        "error",
        "failed",
        "rejected",
    }


def _project_submission_job_id(result: JsonDict) -> str | None:
    job_id = result.get("job_id")
    if job_id is None or (type(job_id) is str and job_id == ""):
        job_id = result.get("scheduler_job_id")
    if job_id is None:
        job_ids = result.get("job_ids")
        if isinstance(job_ids, list) and len(job_ids) == 1:
            job_id = job_ids[0]
    if type(job_id) not in (str, int):
        return None
    candidate = str(job_id)
    # Scheduler adapters may return opaque IDs, while the value must remain a
    # single shell-safe token before it is bound to the project task record.
    return (
        candidate
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:+-]{0,255}", candidate)
        else None
    )


def _project_facade_projection(
    *,
    action: str,
    project_root: Path,
    task_id: str,
    engine: str,
    workdir: Path,
    backend: str,
    delegated: JsonDict,
    execution_allowed: bool,
    execute_requested: bool | None = None,
    extra: JsonDict | None = None,
) -> JsonDict:
    """Expose a compact project result while keeping lifecycle internals private."""

    result = delegated.get("result")
    status_observation = delegated.get("scheduler_observation")
    job_context = result if isinstance(result, dict) else delegated
    result_status = result.get("status") if isinstance(result, dict) else None
    raw_status = (
        str(result_status or delegated.get("result_status") or delegated.get("status") or "unknown")
        .strip()
        .lower()
    )
    if raw_status in {"block", "blocked", "error", "failed", "denied", "missing"}:
        status = "blocked"
    elif raw_status in {"planned", "skip"}:
        status = "planned"
    elif raw_status in {"pass", "passed", "success", "completed"}:
        status = "ok"
    else:
        status = raw_status or "unknown"
    if action == "status" and isinstance(status_observation, dict):
        status = str(status_observation.get("status") or "unknown")
    blockers: list[str] = []
    for key in ("blockers", "status_evidence_blockers", "qualification_blockers"):
        values = delegated.get(key)
        if isinstance(values, list):
            blockers.extend(str(value) for value in values)
    target_error = delegated.get("target_error") or delegated.get("error")
    if isinstance(target_error, dict):
        blockers.append(str(target_error.get("code") or "target_tool_failed"))
    warnings: list[str] = []
    for key in ("warnings", "scientific_warnings"):
        values = delegated.get(key)
        if isinstance(values, list):
            warnings.extend(str(value) for value in values)
    if isinstance(result, dict):
        for key in ("blockers", "warnings", "scientific_warnings"):
            values = result.get(key)
            if isinstance(values, list):
                target = blockers if key == "blockers" else warnings
                target.extend(str(value) for value in values)
    scientific_blockers = {
        blocker.strip().lower()
        for blocker in blockers
        if blocker.strip().lower() in _PROJECT_SCIENTIFIC_WARNING_CODES
    }
    scientific_warnings = {
        warning.strip().lower()
        for warning in warnings
        if warning.strip().lower() in _PROJECT_SCIENTIFIC_WARNING_CODES
    }
    if scientific_blockers:
        scientific_warnings.update(scientific_blockers)
        blockers = [
            blocker for blocker in blockers if blocker.strip().lower() not in scientific_blockers
        ]
    if status == "blocked" and not blockers and scientific_warnings:
        status = "review"
    execution_performed = bool(
        delegated.get("execution_performed")
        or delegated.get("mutating_side_effects_executed")
        or delegated.get("side_effects_executed")
    )
    if isinstance(result, dict):
        execution_performed = execution_performed or bool(
            result.get("execution_performed")
            or result.get("mutating_side_effects_executed")
            or result.get("side_effects_executed")
            or result.get("submission_performed")
            or result.get("submission_attempted")
            or result.get("collection_performed")
            or result.get("analysis_performed")
        )
    remote_execution = result.get("remote_execution") if isinstance(result, dict) else None
    if isinstance(remote_execution, dict):
        execution_performed = execution_performed or remote_execution.get("status") == "completed"
    mode = active_execution_mode() or configured_execution_mode()
    extra_payload = dict(extra or {})
    if action == "submit":
        job_id = _project_submission_job_id(job_context)
        reused = raw_status == "already_running" or job_context.get("submission_reused") is True
        confirmed = (
            reused or raw_status == "submitted"
            or job_context.get("submission_performed") is True
            or delegated.get("scheduler_submission_confirmed") is True
        )
        attempted = (
            confirmed or job_context.get("submission_attempted") is True
            or delegated.get("scheduler_submit_attempted") is True
            or "gromacs_scheduler_submit_failed_check_lock_before_retry" in blockers
        )
        if job_id and confirmed:
            job_ids = [job_id]
            status = "already_running" if reused else "submitted"
            if reused:
                extra_payload["submission_reused"] = True
                if job_context.get("scheduler_terminal_confirmed") is True:
                    status = raw_status
            extra_payload["scheduler_accepted"] = True
            extra_payload["submit_executed"] = not reused
        else:
            job_id, job_ids = None, []
            extra_payload.pop("job_id", None)
            if attempted or raw_status in {"submission_result_unknown", "uncertain"}:
                status = "uncertain"
                extra_payload.update(
                    submission_uncertain=True, next_action="reconcile", retry_permitted=False,
                    scheduler_accepted=False, submit_executed=False,
                )
            elif status == "ok" and engine == "ml":
                if job_context.get("execution_site") == "local":
                    for key in ("source_mode", "execution_completed", "process_started",
                                "output_parsed", "integrity_passed", "files_written"):
                        if key in job_context:
                            extra_payload[key] = job_context[key]
                    extra_payload["result_summary"] = {
                        key: job_context[key] for key in
                        ("input_sha256", "frame_count", "package_version", "model_identity", "output", "output_sha256")
                        if key in job_context
                    }
                    extra_payload["result_summary"].update({
                        "weight_ref": (job_context.get("selection") or {}).get("weight_ref"),
                        "head": (job_context.get("selection") or {}).get("head"),
                        "records": [{key: row[key] for key in (
                            "candidate_id", "energy_ev", "relative_energy_ev", "force_max_ev_per_angstrom",
                            "optimizer_steps", "optimizer_converged", "geometry_sha256",
                        ) if key in row} for row in job_context.get("records", [])],
                    })
                else:
                    from chem_compute_ml.mlip_runtime import project_batch_receipt

                    extra_payload.update(project_batch_receipt(job_context,
                        execution_performed=execution_performed, blockers=blockers))
    else:
        job_id = job_context.get("job_id") or None
        raw_job_ids = job_context.get("job_ids")
        job_ids = (
            [str(value) for value in raw_job_ids if isinstance(value, (str, int))]
            if isinstance(raw_job_ids, list)
            else []
        )
        if isinstance(job_id, (str, int)) and str(job_id) not in job_ids:
            job_ids.insert(0, str(job_id))
    if action == "collect" and execute_requested and isinstance(result, dict):
        from output_identity import collected_file_identity

        collection = extra_payload.get("gromacs_collection") or result
        if isinstance(collection, dict) and isinstance(collection.get("artifacts"), list):
            extra_payload.update(output_identity={}, output_origin="collected")
            try:
                extra_payload["output_identity"] = collected_file_identity(
                    collection, project_root=project_root
                )
            except (ValueError, OSError) as exc:
                code = (
                    str(exc)
                    if isinstance(exc, ValueError) and str(exc).startswith("output_")
                    else "output_collection_binding_failed"
                )
                blockers.append(code)
                status = "blocked"
    run_id = str(extra_payload.pop("run_id", "") or f"run.{mode.value}.{uuid.uuid4().hex[:16]}")
    return {
        "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
        "status": status,
        "action": action,
        "project_root": str(project_root),
        "task_id": task_id,
        "engine": engine,
        "backend": backend,
        "workdir": str(workdir),
        **({"job_id": str(job_id)} if isinstance(job_id, (str, int)) else {}),
        **({"job_ids": job_ids} if job_ids else {}),
        "execution_mode": mode.value,
        "run_id": run_id,
        "execution_allowed": bool(
            execution_allowed and status not in {"blocked", "invalid", "unknown", "uncertain"}
        ),
        "execute_requested": bool(
            execute_requested
            if execute_requested is not None
            else delegated.get("execute_requested") or delegated.get("execute")
        ),
        "execution_performed": execution_performed,
        "quality_status": "not_evaluated",
        "scientific_warnings": sorted(scientific_warnings),
        "evidence_level": "engineering_check" if status in {"ok", "planned"} else "none",
        "blockers": sorted(set(blockers)),
        "next_step": (
            "提交结果尚未确认, 先查询远端锁和队列, 不要重复提交。"
            if status == "uncertain"
            else "作业已提交, 使用返回的作业编号查看进度, 完成后收回结果。"
            if status == "submitted"
            else "结果文件已收回并核对哈希, 可以继续解析和检查计算质量。"
            if status == "collected"
            else "作业已确认失败或取消, 请查看失败说明并核对原始日志后安排下一步。"
            if action == "status" and status in {"failed", "cancelled"}
            else "调度器已确认作业完成, 可收回输出并检查收敛和科学适用性。"
            if action == "status" and status == "completed"
            else "作业仍在队列或运行中, 可继续查看进度与中间结果。"
            if action == "status" and status in {"running", "pending", "waiting"}
            else "作业状态尚未确认, 先核查队列与连接, 不重复提交。"
            if action == "status" and status == "unknown"
            else "已读取进度, 请根据返回的队列和日志观察判断作业状态。"
            if action == "status" and status == "ok"
            else "根据返回的观察和科学警告检查结果, 需要时调整下一步计算。"
            if action == "analyze" and status in {"ok", "review"}
            else "可继续查看检查结果; 这一步没有提交集群作业。"
            if status in {"ok", "planned"}
            else "先处理阻塞原因, 再重复当前项目入口。"
        ),
        "details": {
            **(
                {
                    "submission": result
                }
                if action == "submit" and isinstance(result, dict)
                else {}
            ),
            "target_status": delegated.get("target_result_status"),
            "target_call_status": delegated.get("target_call_status"),
            "target_error": target_error,
            "status_evidence_complete": delegated.get(
                "status_evidence_complete",
                result.get("status_evidence_complete") if isinstance(result, dict) else None,
            ),
            "monitoring_evidence_status": delegated.get("monitoring_evidence_status"),
            **{
                key: delegated[key] if key in delegated else result[key]
                for key in (
                    "scheduler",
                    "scheduler_observation",
                    "progress",
                    "monitor_snapshot",
                    "failure_diagnosis",
                )
                if key in delegated or (isinstance(result, dict) and key in result)
            },
        },
        **(
            {"scheduler_terminal_confirmed": job_context["scheduler_terminal_confirmed"]}
            if "scheduler_terminal_confirmed" in job_context
            else {}
        ),
        "side_effects_executed": execution_performed,
        "mutating_side_effects_executed": bool(
            delegated.get("mutating_side_effects_executed")
            or (isinstance(result, dict) and result.get("submission_attempted"))
        ),
        "can_promote_to_success": False,
        **extra_payload,
    }


_LIFECYCLE_PROTECTED_CONTEXT_FIELDS = frozenset(
    {
        "engine",
        "project_root",
        "workdir",
        "manifest_path",
        "input_file",
        "structure_path",
        "campaign_root",
        "remote_root",
        "remote_workdir",
        "local_dir",
        "backend",
        "target",
        "task_family",
        "logical_task_id",
        "task_id",
        "request_id",
        "submission_locator",
        "submission_ref",
        "expected_remote_hashes",
        "adsorption_scientific_policy",
        "adsorption_scientific_review",
        "remote_input_sources",
        "_project_preparation_plan",
        "project_lease_path",
        "lease_id",
        "authorization_ticket",
        "authorization_ticket_path",
        "execute",
    }
)


def normalize_engine_name(value: object) -> str:
    text = str(value or "").strip().lower().replace("_", "-")
    aliases = {
        "g16": "gaussian",
        "gauss": "gaussian",
        "gaussian16": "gaussian",
        "mlip": "ml",
        "ml_train": "ml",
        "md_engine": "md",
        "quantum-espresso": "quantum_espresso",
        "qe": "quantum_espresso",
    }
    return aliases.get(text, text.replace("-", "_")) or "unknown"
