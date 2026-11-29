"""Coordinate VASP analysis from local collected files or the existing remote collection paths."""
from __future__ import annotations

import posixpath
from pathlib import Path, PurePosixPath

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_mcp_shared import JsonDict
from mcp_operation_values import invalid_remote_artifact_pattern as invalid_remote_artifact_pattern
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import (
    _project_facade_compose_arguments as _project_facade_compose_arguments,
)
from mcp_project_context import _project_facade_projection as _project_facade_projection
from mcp_project_context import (
    _project_facade_remote_lease_block as _project_facade_remote_lease_block,
)
from mcp_project_context import (
    _project_facade_resolve_local_path as _project_facade_resolve_local_path,
)
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload
from mcp_vasp_collection import (
    _project_facade_collect_vasp_outputs,
    _project_facade_collect_vasp_read_only_outputs,
)
from mcp_vasp_parse import _project_facade_vasp_parse_local_outputs
from mcp_vaspkit_analysis import _project_facade_vaspkit_analysis
from servers.authorization import issue_project_operation_ticket as issue_project_operation_ticket
from servers.authorization import validate_project_lease_scope


def _project_facade_vasp_analyze(arguments: JsonDict, *, project_root: Path, task_id: str, workdir: Path, backend: str, execute_requested: bool, delegate, checksum_tool, download, resolve_source) -> JsonDict:
    """Inspect local or collected VASP outputs without scientific promotion."""

    execute_requested = execute_requested and arguments.get("dry_run") is not True
    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="analyze_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    arguments = normalized_arguments
    execution_mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    read_only_remote_collection = execution_mode in {
        ExecutionMode.ASSIST,
        ExecutionMode.REPRODUCIBLE,
    }
    analysis_kind = optional_string(arguments.get("analysis_kind")) or "output"
    normalized_backend = str(backend or "local").strip().lower()
    if optional_string(arguments.get("parser")) == "vaspkit":
        return _project_facade_vaspkit_analysis(
            arguments,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
            backend=normalized_backend,
            execute_requested=execute_requested,
        delegate=delegate, checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)
    if analysis_kind not in {"output", "convergence", "dos", "neb"}:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["vasp_output_analysis_kind_required"],
                "supported_analysis_kinds": ["output", "convergence", "dos", "neb"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    if (
        execute_requested
        and read_only_remote_collection
        and normalized_backend in {"remote", "vasp", "vasp-slurm", "vasp_slurm"}
        and not arguments.get("vasp_output_dir")
    ):
        from vasp_retained_collection import (
            assert_retained_vasp_collection_unchanged,
            load_retained_vasp_collection,
        )

        try:
            retained = load_retained_vasp_collection(arguments)
            if retained is not None:
                output_dir, collection, binding = retained
                parsed = _project_facade_vasp_parse_local_outputs(
                    arguments,
                    project_root=project_root,
                    task_id=task_id,
                    workdir=workdir,
                    output_dir=output_dir,
                    backend=backend,
                    execute_requested=execute_requested,
                    collection=collection,
                delegate=delegate)
                assert_retained_vasp_collection_unchanged(arguments, binding)
                parsed.update(
                    _retained_vasp_collection_pin=binding,
                    execution_performed=False,
                    side_effects_executed=False,
                    mutating_side_effects_executed=False,
                    collect_executed=False,
                )
                return parsed
        except (ValueError, OSError) as exc:
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="vasp",
                workdir=workdir,
                backend=backend,
                delegated={"status": "blocked", "blockers": [str(exc)]},
                execution_allowed=False,
                execute_requested=execute_requested,
                extra={"output_identity": {}, "output_origin": None},
            )
    if normalized_backend == "local":
        output_dir_value = optional_string(arguments.get("vasp_output_dir")) or str(workdir)
        output_dir = Path(output_dir_value).resolve(strict=False)
        if not output_dir.is_dir():
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="vasp",
                workdir=workdir,
                backend=backend,
                delegated={"status": "blocked", "blockers": ["vasp_output_dir_missing"]},
                execution_allowed=False,
                execute_requested=execute_requested,
            )
        return _project_facade_vasp_parse_local_outputs(
            arguments,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
            output_dir=output_dir,
            backend=backend,
            execute_requested=execute_requested,
        delegate=delegate)

    if normalized_backend not in {"remote", "vasp", "vasp-slurm", "vasp_slurm"}:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": ["vasp_remote_backend_required"]},
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    return _analyze_remote_vasp_outputs(arguments=arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, execute_requested=execute_requested, normalized_backend=normalized_backend, read_only_remote_collection=read_only_remote_collection, analysis_kind=analysis_kind, delegate=delegate, checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)


def _analyze_remote_vasp_outputs(*, arguments, project_root, task_id, workdir, backend, execute_requested, normalized_backend, read_only_remote_collection, analysis_kind, delegate, checksum_tool, download, resolve_source):
    """Select and collect remote outputs before invoking the existing local parser."""
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    if not remote_workdir:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": ["remote_workdir_required"]},
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    requested_artifact_names = arguments.get("artifact_names")
    if read_only_remote_collection and not requested_artifact_names:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["vasp_artifact_names_required_for_read_only_collection"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    artifact_names = [
        str(name)
        for name in requested_artifact_names
        or ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml", "vasp.err", "INCAR", "POSCAR"]
    ]
    from project_neb import safe_neb_artifact_name

    if not artifact_names or any(
        invalid_remote_artifact_pattern(name) or (
            PurePosixPath(name).name != name
            and not (analysis_kind == "neb" and safe_neb_artifact_name(name))
        )
        for name in artifact_names
    ):
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": ["vasp_artifact_names_invalid"]},
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    local_dir_value = optional_string(arguments.get("local_dir")) or str(workdir)
    local_dir, local_dir_error = _project_facade_resolve_local_path(
        local_dir_value,
        project_root=project_root,
        field="local_dir",
    )
    if local_dir_error is not None or local_dir is None:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=local_dir_error or {"status": "blocked", "blockers": ["local_dir_invalid"]},
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    lease_block: JsonDict | None = None
    if not read_only_remote_collection:
        lease_block = _project_facade_remote_lease_block(
            arguments,
            project_root=project_root,
            engine="vasp",
            operation="analyze",
            remote_paths=[remote_workdir],
        )
        if lease_block is not None:
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="vasp",
                workdir=workdir,
                backend=backend,
                delegated=lease_block,
                execution_allowed=False,
                execute_requested=execute_requested,
            )

    collect_arguments: JsonDict = {
        "backend": normalized_backend,
        "target": optional_string(arguments.get("target")),
        "remote_workdir": remote_workdir,
        "local_dir": str(local_dir),
        "artifact_names": artifact_names,
        "dry_run": not execute_requested,
        "timeout_seconds": arguments.get("timeout_seconds") or 600,
        "resources": dict(arguments.get("resources") or {}),
        "execute": execute_requested,
    }
    internal_authorization: JsonDict | None = None
    project_authorization: JsonDict | None = None
    if (
        execute_requested
        and not read_only_remote_collection
        and not optional_string(arguments.get("authorization_ticket_path"))
    ):
        if optional_string(arguments.get("project_lease_path")) or optional_string(
            arguments.get("lease_id")
        ):
            project_authorization = validate_project_lease_scope(
                {**arguments, "project_root": str(project_root)},
                target=optional_string(arguments.get("target")),
                engine="vasp",
                operation="analyze",
                remote_paths=[remote_workdir],
                resources=dict(arguments.get("resources") or {}),
            )
            if project_authorization.get("status") != "authorized":
                return _project_facade_projection(
                    action="analyze",
                    project_root=project_root,
                    task_id=task_id,
                    engine="vasp",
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
                    execute_requested=execute_requested,
                    extra={"project_authorization": project_authorization},
                )
            collect_arguments["project_lease_path"] = project_authorization["lease_path"]
            collect_arguments["lease_id"] = project_authorization["lease_id"]
            collect_arguments["project_operation"] = "analyze"
            collect_arguments["project_engine"] = "vasp"
            collect_arguments["project_root"] = str(project_root)
        else:
            internal_authorization = issue_project_operation_ticket(
                arguments,
                action="remote_collect_vasp_artifacts",
                engine="vasp",
                operation="analyze",
                target=optional_string(arguments.get("target")),
                remote_paths=[remote_workdir],
                expected_artifacts=artifact_names,
                command_candidates=["remote_collect_vasp_artifacts"],
            )
            if internal_authorization.get("status") != "authorized":
                return _project_facade_projection(
                    action="analyze",
                    project_root=project_root,
                    task_id=task_id,
                    engine="vasp",
                    workdir=workdir,
                    backend=backend,
                    delegated=internal_authorization,
                    execution_allowed=False,
                    execute_requested=execute_requested,
                    extra={"internal_authorization": internal_authorization},
                )
            collect_arguments["authorization_ticket_path"] = internal_authorization["ticket_path"]
    elif optional_string(arguments.get("authorization_ticket_path")):
        collect_arguments["authorization_ticket_path"] = arguments["authorization_ticket_path"]
    return _collect_and_parse_remote_vasp_outputs(arguments=arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, execute_requested=execute_requested, read_only_remote_collection=read_only_remote_collection, artifact_names=artifact_names, remote_workdir=remote_workdir, local_dir=local_dir, collect_arguments=collect_arguments, internal_authorization=internal_authorization, project_authorization=project_authorization, delegate=delegate, checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)


def _collect_and_parse_remote_vasp_outputs(*, arguments, project_root, task_id, workdir, backend, execute_requested, read_only_remote_collection, artifact_names, remote_workdir, local_dir, collect_arguments, internal_authorization, project_authorization, delegate, checksum_tool, download, resolve_source):
    """Report a preview or verify collected bytes before parsing VASP results."""
    if not execute_requested:
        target_tools = [
            {
                "server": "remote-transfer",
                "tool": "remote_transfer_get",
                "arguments": {
                    "target": optional_string(arguments.get("target")),
                    "remote_path": posixpath.join(remote_workdir, name),
                    "local_path": str(local_dir / name),
                    "allowed_local_root": str(local_dir),
                },
            }
            for name in artifact_names
        ]
        if not read_only_remote_collection:
            target_tools = [
                {
                    "server": "remote-transfer",
                    "tool": "remote_collect_vasp_artifacts",
                    "arguments": collect_arguments,
                }
            ]
        planned = {
            "status": "planned",
            "call_status": "ok",
            "result_status": "planned",
            "result": {
                "status": "planned",
                "target_tool": target_tools[0],
                "target_tools": target_tools,
                "collection_strategy": (
                    "per_file_remote_transfer"
                    if read_only_remote_collection
                    else "authorized_remote_archive"
                ),
            },
        }
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=planned,
            execution_allowed=True,
            execute_requested=False,
            extra=(
                {"internal_authorization": internal_authorization}
                if internal_authorization
                else None
            ),
        )
    collect_delegated = (
        _project_facade_collect_vasp_read_only_outputs(
            arguments=arguments,
            project_root=project_root,
            local_dir=local_dir,
            remote_workdir=remote_workdir,
            expected_artifacts=artifact_names,
        checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)
        if read_only_remote_collection
        else delegate(
            server="remote-transfer",
            tool="remote_collect_vasp_artifacts",
            arguments=collect_arguments,
        )
    )
    collection, collection_blockers = _project_facade_collect_vasp_outputs(
        collect_delegated,
        project_root=project_root,
        local_dir=local_dir,
        remote_workdir=remote_workdir,
        expected_artifacts=artifact_names,
        target=optional_string(arguments.get("target")),
        create_observation=read_only_remote_collection,
    )
    if collection_blockers:
        blocked = {
            **collect_delegated,
            "status": "blocked",
            "result_status": "blocked",
            "result": {
                **_project_facade_result_payload(collect_delegated),
                "status": "blocked",
                "blockers": collection_blockers,
            },
        }
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=blocked,
            execution_allowed=False,
            execute_requested=execute_requested,
            extra={
                "vasp_collection": collection,
                **(
                    {"internal_authorization": internal_authorization}
                    if internal_authorization
                    else {}
                ),
            },
        )
    return _project_facade_vasp_parse_local_outputs(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        output_dir=local_dir,
        backend=backend,
        execute_requested=execute_requested,
        collection=collection,
        internal_authorization=project_authorization or internal_authorization,
    delegate=delegate)
