"""Project artifact collection coordination; host wrappers own task recording and authorization scope."""
from __future__ import annotations

import json
import posixpath
from pathlib import Path, PurePosixPath

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_compute_core.file_output import publish_new_bytes
from chem_mcp_shared import JsonDict, is_remote_sensitive_content_name
from mcp_collection_files import (
    _check_new_collection_manifest,
    _nested_collection_source_attestations,
    _validate_remote_collection_source_attestation_argument,
)
from mcp_md_collection import _project_facade_collect_gromacs_artifacts
from mcp_operation_values import invalid_remote_artifact_pattern as invalid_remote_artifact_pattern
from mcp_operation_values import optional_string as optional_string
from mcp_profiles import PROJECT_FACADE_CONTRACT_VERSION as PROJECT_FACADE_CONTRACT_VERSION
from mcp_project_context import (
    _project_facade_compose_arguments as _project_facade_compose_arguments,
)
from mcp_project_context import (
    _project_facade_delegated_blocked as _project_facade_delegated_blocked,
)
from mcp_project_context import _project_facade_dry_run as _project_facade_dry_run
from mcp_project_context import _project_facade_project_and_task as _project_facade_project_and_task
from mcp_project_context import _project_facade_projection as _project_facade_projection
from mcp_project_context import (
    _project_facade_remote_lease_block as _project_facade_remote_lease_block,
)
from mcp_project_context import (
    _project_facade_remote_ml_manifest_error as _project_facade_remote_ml_manifest_error,
)
from mcp_project_context import (
    _project_facade_resolve_local_path as _project_facade_resolve_local_path,
)
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload
from mcp_project_context import normalize_engine_name as normalize_engine_name
from mcp_vasp_collection import (
    _project_facade_collect_vasp_outputs,
    _project_facade_collect_vasp_read_only_outputs,
    _project_facade_preflight_vasp_submission_collection,
)
from project_tasks import latest_task
from servers.authorization import assert_no_reparse_path, validate_project_lease_scope

_SAFE_GAUSSIAN_COLLECTION_SUFFIXES = frozenset({".chk", ".fchk", ".log", ".out"})


def _project_facade_collect(arguments: JsonDict, *, engine_call, native_application, legacy_collect, checksum_tool, download, resolve_source) -> JsonDict:
    if shared := native_application("collect", arguments):
        return shared
    """Collect project artifacts while keeping transfer details behind the facade."""

    project_root, task_id, workdir, error = _project_facade_project_and_task(arguments)
    engine = normalize_engine_name(arguments.get("engine"))
    backend = optional_string(arguments.get("backend")) or "remote"
    if error is not None or project_root is None or task_id is None or workdir is None:
        return {
            "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
            "action": "collect",
            "engine": engine,
            **(error or {"status": "blocked", "blockers": ["project_context_invalid"]}),
            "execution_allowed": False,
            "execute_requested": arguments.get("execute") is True,
            "quality_status": "not_evaluated",
            "scientific_warnings": [],
            "evidence_level": "none",
            "can_promote_to_success": False,
        }
    manifest_error = _project_facade_remote_ml_manifest_error(
        arguments,
        backend=backend,
        action="collect",
    )
    if engine == "ml" and manifest_error is not None:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=manifest_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="collect_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    arguments = normalized_arguments
    require_authenticated_source, source_attestation, source_error = _collection_source_arguments(
        arguments=arguments, project_root=project_root, task_id=task_id, engine=engine,
        workdir=workdir, backend=backend,
    )
    if source_error is not None:
        return source_error
    collector = optional_string(arguments.get("collector"))
    submission_output = arguments.get("submission_output")
    if collector is not None or submission_output is not None:
        return _collect_submission_outputs(
            arguments=arguments,
            backend=backend,
            collector=collector,
            engine=engine,
            legacy_collect=legacy_collect,
            project_root=project_root,
            source_attestation=source_attestation,
            submission_output=submission_output,
            task_id=task_id,
            workdir=workdir,
        )
    source_error = _collection_source_requirements(
        arguments=arguments, project_root=project_root, task_id=task_id, engine=engine,
        workdir=workdir, backend=backend, source_attestation=source_attestation,
        require_authenticated_source=require_authenticated_source,
    )
    if source_error is not None:
        return source_error
    internal_authorization: JsonDict | None = None
    project_authorization: JsonDict | None = None
    execution_mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    read_only_remote_collection = execution_mode in {
        ExecutionMode.ASSIST,
        ExecutionMode.REPRODUCIBLE,
    }
    if engine not in {"vasp", "gaussian"}:
        return _collect_other_engine_outputs(
            arguments=arguments,
            backend=backend,
            checksum_tool=checksum_tool,
            download=download,
            engine=engine,
            engine_call=engine_call,
            internal_authorization=internal_authorization,
            project_authorization=project_authorization,
            project_root=project_root,
            read_only_remote_collection=read_only_remote_collection,
            task_id=task_id,
            workdir=workdir,
        )
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    if backend != "local" and not remote_workdir:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["remote_workdir_required"],
                "message": "远端收集必须明确提供远端工作目录, 不能回退到本机任务目录。",
            },
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    remote_workdir = remote_workdir or str(workdir)
    local_dir_value = optional_string(arguments.get("local_dir")) or str(workdir)
    local_dir, local_error = _project_facade_resolve_local_path(
        local_dir_value, project_root=project_root, field="local_dir"
    )
    if local_error or local_dir is None:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=local_error or {"status": "blocked", "blockers": ["local_dir_outside_project"]},
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    if backend != "local" and read_only_remote_collection:
        return _collect_daily_quantum_outputs(
            arguments=arguments,
            backend=backend,
            checksum_tool=checksum_tool,
            download=download,
            engine=engine,
            local_dir=local_dir,
            project_root=project_root,
            remote_workdir=remote_workdir,
            resolve_source=resolve_source,
            task_id=task_id,
            workdir=workdir,
        )
    return _collect_legacy_outputs(
        arguments=arguments, project_root=project_root, task_id=task_id,
        engine=engine, workdir=workdir, backend=backend, local_dir=local_dir,
        remote_workdir=remote_workdir, legacy_collect=legacy_collect,
    )


def _collect_legacy_outputs(*, arguments, project_root, task_id, engine, workdir,
                            backend, local_dir, remote_workdir, legacy_collect) -> JsonDict:
    """Keep historical and controlled collectors on their existing execution contract."""
    lease_block = _project_facade_remote_lease_block(
        arguments,
        project_root=project_root,
        engine=engine,
        operation="collect",
        remote_paths=[remote_workdir],
    )
    if lease_block is not None:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=lease_block,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    collect_arguments: JsonDict = {
        "engine": engine,
        "project_root": str(project_root),
        "target": optional_string(arguments.get("target")),
        "backend": backend,
        "remote_workdir": remote_workdir,
        "local_dir": str(local_dir),
        "artifact_names": [str(item) for item in arguments.get("artifact_names") or []],
        "dry_run": _project_facade_dry_run(arguments),
        "execute": bool(arguments.get("execute", False)),
    }
    for key in ("project_lease_path", "lease_id", "project_operation"):
        if arguments.get(key) is not None:
            collect_arguments[key] = arguments[key]
    collect_arguments["project_root"] = str(project_root)
    if arguments.get("manifest_path") is not None:
        collect_arguments["manifest_path"] = arguments["manifest_path"]
    for key in ("parameters", "resources", "task_id", "logical_task_id"):
        if arguments.get(key) is not None:
            collect_arguments[key] = arguments[key]
    nested_collect = arguments.get("collect_arguments")
    if isinstance(nested_collect, dict):
        collect_arguments["collect_arguments"] = dict(nested_collect)
    delegated = legacy_collect(collect_arguments)
    return _project_facade_projection(
        action="collect",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=delegated,
        execution_allowed=lease_block is None,
        execute_requested=arguments.get("execute") is True,
        extra={"collect_executed": bool(delegated.get("side_effects_executed"))},
    )


def _collect_submission_outputs(*, arguments, backend, collector, engine, legacy_collect, project_root, source_attestation, submission_output, task_id, workdir) -> JsonDict:
    """Collect an existing submission reference through its original collector contract."""
    if (
        collector != "vasp_submission"
        or engine != "vasp"
        or submission_output is None
        or backend == "local"
        or source_attestation is not None
    ):
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["original_vasp_submission_collection_request_invalid"],
            },
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    trusted_target: str | None = None
    trusted_remote_workdir: str | None = None
    if arguments.get("execute") is True and arguments.get("dry_run") is not True:
        try:
            trusted_target, trusted_remote_workdir = (
                _project_facade_preflight_vasp_submission_collection(
                    submission_output,
                    project_root=project_root,
                    task_id=task_id,
                    workdir=workdir,
                    requested_target=optional_string(arguments.get("target")),
                    requested_remote_workdir=optional_string(arguments.get("remote_workdir")),
                    project_task_record=latest_task(arguments),
                )
            )
        except (TypeError, ValueError, OSError, RuntimeError):
            return _project_facade_projection(
                action="collect",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated={
                    "status": "blocked",
                    "blockers": ["original_vasp_submission_project_binding_invalid"],
                    "source_issuance_authenticated": False,
                },
                execution_allowed=False,
                execute_requested=True,
                extra={
                    "collection_origin": "original_signed_submission",
                    "source_issuance_authenticated": False,
                    "details": {
                        "collection": {
                            "collection_origin": "original_signed_submission",
                            "source_issuance_authenticated": False,
                        }
                    },
                },
            )
        lease_arguments = {**arguments, "target": trusted_target}
        lease_block = _project_facade_remote_lease_block(
            lease_arguments,
            project_root=project_root,
            engine="vasp",
            operation="collect",
            remote_paths=[trusted_remote_workdir],
        )
        if lease_block is not None:
            return _project_facade_projection(
                action="collect",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated=lease_block,
                execution_allowed=False,
                execute_requested=True,
                extra={
                    "collection_origin": "original_signed_submission",
                    "source_issuance_authenticated": False,
                    "details": {
                        "collection": {
                            "collection_origin": "original_signed_submission",
                            "source_issuance_authenticated": False,
                        }
                    },
                },
            )
    delegated = legacy_collect(
        {
            "engine": "vasp",
            "collector": "vasp_submission",
            "submission_output": submission_output,
            "execute": arguments.get("execute") is True,
            "dry_run": _project_facade_dry_run(arguments),
            "require_authenticated_source": True,
        }
    )
    nested_result = delegated.get("result")
    payload = nested_result if isinstance(nested_result, dict) else delegated
    source_authenticated = payload.get("source_issuance_authenticated") is True
    return _project_facade_projection(
        action="collect",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=delegated,
        execution_allowed=not _project_facade_delegated_blocked(delegated),
        execute_requested=arguments.get("execute") is True,
        extra={
            "collect_executed": bool(
                payload.get("collection_write_confirmed")
                or payload.get("remote_artifact_transfer_executed")
            ),
            "side_effects_executed": bool(
                payload.get("remote_read_attempted")
                or payload.get("collection_write_confirmed")
            ),
            "mutating_side_effects_executed": bool(payload.get("collection_write_confirmed")),
            "collection_origin": payload.get("collection_origin"),
            "source_issuance_authenticated": source_authenticated,
            "details": {"collection": payload},
        },
    )


def _collect_other_engine_outputs(*, arguments, backend, checksum_tool, download, engine, engine_call, internal_authorization, project_authorization, project_root, read_only_remote_collection, task_id, workdir) -> JsonDict:
    """Collect MD and ML outputs through their existing engine actions and measured manifests."""
    lease_block = None
    if (
        engine in {"ml", "md"}
        and backend != "local"
        and arguments.get("execute") is True
        and arguments.get("dry_run") is not True
        and not (engine == "md" and read_only_remote_collection)
    ):
        manifest_path = optional_string(arguments.get("manifest_path"))
        remote_paths = [manifest_path] if manifest_path else []
        if engine == "md":
            md_remote_workdir = optional_string(arguments.get("remote_workdir"))
            md_tpr_path = optional_string(arguments.get("tpr_path"))
            if md_remote_workdir and md_tpr_path and not md_tpr_path.startswith("/"):
                md_tpr_path = posixpath.join(md_remote_workdir, md_tpr_path)
            remote_paths.extend(
                path
                for path in (
                    md_remote_workdir,
                    md_tpr_path,
                )
                if path
            )
        lease_block = _project_facade_remote_lease_block(
            arguments,
            project_root=project_root,
            engine=engine,
            operation="collect",
            remote_paths=remote_paths,
        )
        if lease_block is not None:
            return _project_facade_projection(
                action="collect",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated=lease_block,
                execution_allowed=False,
                execute_requested=arguments.get("execute") is True,
            )
        if not optional_string(arguments.get("authorization_ticket_path")):
            project_authorization = validate_project_lease_scope(
                {**arguments, "project_root": str(project_root)},
                target=optional_string(arguments.get("target")),
                engine=engine,
                operation="collect",
                remote_paths=remote_paths,
                resources=dict(arguments.get("resources") or {}),
            )
            if project_authorization.get("status") != "authorized":
                return _project_facade_projection(
                    action="collect",
                    project_root=project_root,
                    task_id=task_id,
                    engine=engine,
                    workdir=workdir,
                    backend=backend,
                    delegated={
                        "status": "blocked",
                        "blockers": list(
                            project_authorization.get("blockers") or ["project_lease_required"]
                        ),
                        "authorization": project_authorization,
                    },
                    execution_allowed=False,
                    execute_requested=arguments.get("execute") is True,
                    extra={"project_authorization": project_authorization},
                )
            arguments.update(
                {
                    "project_lease_path": project_authorization["lease_path"],
                    "lease_id": project_authorization["lease_id"],
                    "project_operation": "collect",
                    "project_root": str(project_root),
                }
            )
    md_local_dir: Path | None = None
    md_remote_workdir = optional_string(arguments.get("remote_workdir"))
    if engine == "md":
        if backend != "local" and not md_remote_workdir and arguments.get("execute") is True:
            return _project_facade_projection(
                action="collect",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated={
                    "status": "blocked",
                    "blockers": ["remote_workdir_required"],
                },
                execution_allowed=False,
                execute_requested=arguments.get("execute") is True,
            )
        local_dir_value = optional_string(arguments.get("local_dir")) or str(workdir)
        md_local_dir, local_dir_error = _project_facade_resolve_local_path(
            local_dir_value,
            project_root=project_root,
            field="local_dir",
        )
        if local_dir_error is not None or md_local_dir is None:
            return _project_facade_projection(
                action="collect",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated=local_dir_error
                or {"status": "blocked", "blockers": ["local_dir_invalid"]},
                execution_allowed=False,
                execute_requested=arguments.get("execute") is True,
            )
    engine_result = engine_call(
        engine=engine,
        action="collect",
        arguments=arguments,
    )
    extra: JsonDict = {}
    if (
        engine == "md"
        and backend != "local"
        and arguments.get("execute") is True
        and arguments.get("dry_run") is not True
        and md_local_dir is not None
    ):
        engine_result, collection, analysis_handoff = _project_facade_collect_gromacs_artifacts(
            engine_result,
            arguments=arguments,
            project_root=project_root,
            local_dir=md_local_dir,
            remote_workdir=str(md_remote_workdir or ""),
        checksum_tool=checksum_tool, download=download)
        extra.update(
            {
                "gromacs_collection": collection,
                "analysis_handoff": analysis_handoff,
                "collect_executed": bool(engine_result.get("side_effects_executed")),
            }
        )
    if project_authorization:
        extra["project_authorization"] = project_authorization
    if internal_authorization:
        extra["internal_authorization"] = internal_authorization
    return _project_facade_projection(
        action="collect",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=engine_result,
        execution_allowed=lease_block is None,
        execute_requested=arguments.get("execute") is True,
        extra=extra or None,
    )


def _collect_daily_quantum_outputs(*, arguments, backend, checksum_tool, download, engine, local_dir, project_root, remote_workdir, resolve_source, task_id, workdir) -> JsonDict:
    """Collect explicitly named daily VASP and Gaussian artifacts through read-only remote transfers."""
    from project_neb import safe_neb_artifact_name

    names = [str(name) for name in arguments.get("artifact_names") or []]
    names_precheck_blocked = False
    requested_manifest = None
    manifest_blocker = None
    if engine == "vasp" and arguments.get("manifest_path"):
        requested_manifest = Path(str(arguments["manifest_path"])).expanduser()
        if not requested_manifest.is_absolute():
            requested_manifest = project_root / requested_manifest
        try:
            assert_no_reparse_path(project_root, requested_manifest)
            if not requested_manifest.resolve().is_relative_to(project_root):
                raise ValueError("manifest_path_outside_project")
            _check_new_collection_manifest(requested_manifest, (local_dir / name for name in names))
        except (ValueError, OSError) as exc:
            manifest_blocker = (
                "collection_manifest_exists" if isinstance(exc, FileExistsError)
                else "collection_manifest_path_invalid"
            )
    if manifest_blocker:
        delegated = {"status": "blocked", "blockers": [manifest_blocker]}
        names_precheck_blocked = True
    elif arguments.get("execute") is not True or arguments.get("dry_run") is True:
        delegated = {"status": "planned", "blockers": []}
    elif not names or any(
        invalid_remote_artifact_pattern(name)
        or (
            PurePosixPath(name).name != name
            and not (engine == "vasp" and safe_neb_artifact_name(name))
        )
        or is_remote_sensitive_content_name(name)
        or (
            engine == "gaussian"
            and Path(name).suffix.lower() not in _SAFE_GAUSSIAN_COLLECTION_SUFFIXES
        )
        for name in names
    ):
        delegated = {"status": "blocked", "blockers": ["explicit_safe_artifact_names_required"]}
        names_precheck_blocked = True
    else:
        delegated = _project_facade_collect_vasp_read_only_outputs(
            arguments=arguments,
            project_root=project_root,
            local_dir=local_dir,
            remote_workdir=remote_workdir,
            expected_artifacts=names,
        checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)
    payload = _project_facade_result_payload(delegated)
    retained_collection: JsonDict = {}
    if (
        engine == "vasp"
        and not names_precheck_blocked
        and arguments.get("execute") is True
        and arguments.get("dry_run") is not True
    ):
        # Nothing was read when the name precheck failed; don't add
        # "outputs missing" noise on top of the real blocker.
        retained_collection, collection_blockers = _project_facade_collect_vasp_outputs(
            delegated,
            project_root=project_root,
            local_dir=local_dir,
            remote_workdir=remote_workdir,
            expected_artifacts=names,
            target=optional_string(arguments.get("target")),
            create_observation=True,
        )
        if collection_blockers:
            payload = {
                **payload,
                "status": "blocked",
                "blockers": sorted(
                    set([*(payload.get("blockers") or []), *collection_blockers])
                ),
            }
            delegated = {
                **delegated,
                "status": "blocked",
                "result": payload,
            }
    if requested_manifest is not None and payload.get("status") == "collected":
        payload = {**payload, "manifest_path": str(requested_manifest)}
        try:
            _check_new_collection_manifest(
                requested_manifest, (local_dir / name for name in names)
            )
            publish_new_bytes(
                requested_manifest, json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            )
        except (ValueError, OSError) as exc:
            payload = {**payload, "status": "blocked", "blockers": [
                "collection_manifest_exists" if isinstance(exc, FileExistsError)
                else "collection_manifest_publish_failed"
            ]}
        delegated = {**delegated, "status": payload["status"], "result": payload}
    return _project_facade_projection(
        action="collect",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=delegated,
        execution_allowed=False,
        execute_requested=arguments.get("execute") is True,
        extra={
            "collect_executed": bool(
                delegated.get("side_effects_executed") or payload.get("status") == "collected"
            ),
            "details": {"collection": payload},
            **({"vasp_collection": retained_collection} if retained_collection else {}),
        },
    )


def _collection_source_arguments(*, arguments, project_root, task_id, engine, workdir, backend):
    require_authenticated_source = arguments.get("require_authenticated_source", False)
    if type(require_authenticated_source) is not bool:
        return None, None, (_project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["authenticated_source_requirement_invalid"],
            },
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        ))
    source_attestations = [
        value
        for value in (
            arguments.get("source_attestation"),
            *_nested_collection_source_attestations(arguments.get("collect_arguments")),
        )
        if value is not None
    ]
    if source_attestations and any(
        value != source_attestations[0] for value in source_attestations[1:]
    ):
        source_attestation_error = {
            "status": "BLOCK",
            "blockers": ["source_attestation_conflict"],
            "source_issuance_authenticated": False,
        }
    else:
        source_attestation = source_attestations[0] if source_attestations else None
        _, source_attestation_error = _validate_remote_collection_source_attestation_argument(
            source_attestation
        )
    if source_attestation_error is not None:
        return None, None, (_project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=source_attestation_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        ))
    return require_authenticated_source, source_attestation, None



def _collection_source_requirements(*, arguments, project_root, task_id, engine, workdir, backend, source_attestation, require_authenticated_source):
    if source_attestation is not None:
        collection_origin = "local_import" if backend == "local" else "generic_remote_transfer"
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["source_attestation_verifier_unavailable"],
                "collection_origin": collection_origin,
                "source_issuance_authenticated": False,
            },
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
            extra={
                "details": {
                    "collection": {
                        "collection_origin": collection_origin,
                        "source_issuance_authenticated": False,
                    }
                }
            },
        )
    if require_authenticated_source:
        collection_origin = "local_import" if backend == "local" else "generic_remote_transfer"
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["authenticated_source_required_for_project_collection"],
                "collection_origin": collection_origin,
                "source_issuance_authenticated": False,
            },
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
            extra={
                "details": {
                    "collection": {
                        "collection_origin": collection_origin,
                        "source_issuance_authenticated": False,
                    }
                }
            },
        )
    return None
