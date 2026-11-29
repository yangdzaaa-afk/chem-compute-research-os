"""Coordinate Gaussian analysis from collected logs and the existing remote collection paths."""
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
from mcp_gaussian_collection import (
    _project_facade_collect_gaussian_log,
    _project_facade_collect_gaussian_read_only_log,
)
from mcp_gaussian_parse import (
    _project_facade_gaussian_analysis_feedback,
    _project_facade_gaussian_analysis_result,
    _project_facade_gaussian_parse_snapshot,
    gaussian_parse_tool_selection,
)
from mcp_operation_values import invalid_remote_artifact_pattern as invalid_remote_artifact_pattern
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import (
    _project_facade_compose_arguments as _project_facade_compose_arguments,
)
from mcp_project_context import (
    _project_facade_delegated_blocked as _project_facade_delegated_blocked,
)
from mcp_project_context import _project_facade_projection as _project_facade_projection
from mcp_project_context import (
    _project_facade_remote_lease_block as _project_facade_remote_lease_block,
)
from mcp_project_context import (
    _project_facade_resolve_local_path as _project_facade_resolve_local_path,
)
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload
from servers.authorization import issue_project_operation_ticket as issue_project_operation_ticket
from servers.authorization import validate_project_lease_scope


def _project_facade_gaussian_analyze(arguments: JsonDict, *, project_root: Path, task_id: str, workdir: Path, backend: str, execute_requested: bool, delegate, checksum_tool, download, resolve_source) -> JsonDict:
    """Parse a local or collected Gaussian log without promoting scientific status."""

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
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    arguments = normalized_arguments
    parser_name = optional_string(arguments.get("parser")) or "text_summary"
    parser_tool, parser_backend, parser_detail = gaussian_parse_tool_selection(parser_name)
    if parser_tool != "gaussian_parse_log_summary":
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["gaussian_log_parser_required"],
                "supported_parsers": ["text_summary"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    normalized_backend = str(backend or "local").strip().lower()
    execution_mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    read_only_remote_collection = execution_mode in {
        ExecutionMode.ASSIST,
        ExecutionMode.REPRODUCIBLE,
    }
    if normalized_backend == "local":
        return _analyze_local_gaussian_log(
            arguments=arguments,
            backend=backend,
            delegate=delegate,
            execute_requested=execute_requested,
            parser_backend=parser_backend,
            parser_detail=parser_detail,
            parser_tool=parser_tool,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
        )

    if normalized_backend not in {"remote", "gaussian", "gaussian-slurm", "gaussian_slurm"}:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["gaussian_remote_backend_required"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    return _analyze_remote_gaussian_log(arguments=arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, execute_requested=execute_requested, normalized_backend=normalized_backend, read_only_remote_collection=read_only_remote_collection, parser_tool=parser_tool, parser_backend=parser_backend, parser_detail=parser_detail, delegate=delegate, checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)


def _analyze_local_gaussian_log(*, arguments, backend, delegate, execute_requested, parser_backend, parser_detail, parser_tool, project_root, task_id, workdir) -> JsonDict:
    """Validate a local project log and parse a measured snapshot with the selected parser."""
    log_path_value = optional_string(arguments.get("log_path"))
    if not log_path_value:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["gaussian_log_path_required"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    log_path = Path(log_path_value).resolve(strict=False)
    if not log_path.is_relative_to(project_root.resolve()):
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["log_path_outside_project"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    if not log_path.is_file():
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["gaussian_log_missing"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    delegated = _project_facade_gaussian_parse_snapshot(
        log_path,
        parser_tool=parser_tool,
        max_bytes=arguments.get("max_bytes"),
    delegate=delegate)
    if _project_facade_delegated_blocked(delegated):
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=delegated,
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    analysis_result, scientific_warnings = _project_facade_gaussian_analysis_result(
        delegated,
        parser_backend=parser_backend or "text_summary",
    )
    enriched = {
        **delegated,
        "result": {
            **_project_facade_result_payload(delegated),
            **analysis_result,
            "scientific_warnings": scientific_warnings,
        },
    }
    return _project_facade_projection(
        action="analyze",
        project_root=project_root,
        task_id=task_id,
        engine="gaussian",
        workdir=workdir,
        backend=backend,
        delegated=enriched,
        execution_allowed=True,
        execute_requested=execute_requested,
        extra={
            "analysis_result": analysis_result,
            **delegated.get("output_binding", {}),
            "analysis_feedback": _project_facade_gaussian_analysis_feedback(
                analysis_result,
                scientific_warnings=scientific_warnings,
            ),
            "parser_backend": parser_detail or "text log summary",
        },
    )


def _analyze_remote_gaussian_log(*, arguments, project_root, task_id, workdir, backend, execute_requested, normalized_backend, read_only_remote_collection, parser_tool, parser_backend, parser_detail, delegate, checksum_tool, download, resolve_source):
    """Select the Gaussian log and preserve its existing remote collection authorization."""
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    log_name = optional_string(arguments.get("gaussian_log_name"))
    input_name = optional_string(arguments.get("input_file"))
    if not log_name and input_name:
        # Gaussian writes <input stem>.log next to the input; same rule as submit.
        log_name = PurePosixPath(input_name).stem + ".log"
    blockers = ["remote_workdir_required"] if not remote_workdir else []
    if not log_name:
        blockers.append("gaussian_log_name_required")
    elif (
        invalid_remote_artifact_pattern(log_name)
        or PurePosixPath(log_name).name != log_name
        or not log_name.lower().endswith((".log", ".out"))
    ):
        blockers.append("gaussian_log_name_invalid")
    if blockers:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": blockers},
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
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=local_dir_error or {"status": "blocked", "blockers": ["local_dir_invalid"]},
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    remote_paths = [remote_workdir]
    lease_block: JsonDict | None = None
    if not read_only_remote_collection:
        lease_block = _project_facade_remote_lease_block(
            arguments,
            project_root=project_root,
            engine="gaussian",
            operation="analyze",
            remote_paths=remote_paths,
        )
        if lease_block is not None:
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="gaussian",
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
        "artifact_names": [log_name],
        "recursive": False,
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
                engine="gaussian",
                operation="analyze",
                remote_paths=remote_paths,
                resources=dict(arguments.get("resources") or {}),
            )
            if project_authorization.get("status") != "authorized":
                return _project_facade_projection(
                    action="analyze",
                    project_root=project_root,
                    task_id=task_id,
                    engine="gaussian",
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
            collect_arguments.update(
                {
                    "project_lease_path": project_authorization["lease_path"],
                    "lease_id": project_authorization["lease_id"],
                    "project_operation": "analyze",
                    "project_engine": "gaussian",
                    "project_root": str(project_root),
                }
            )
        else:
            internal_authorization = issue_project_operation_ticket(
                arguments,
                action="remote_collect_gaussian_outputs",
                engine="gaussian",
                operation="analyze",
                target=optional_string(arguments.get("target")),
                remote_paths=remote_paths,
                expected_artifacts=[log_name],
                command_candidates=["remote_collect_gaussian_outputs"],
            )
            if internal_authorization.get("status") != "authorized":
                return _project_facade_projection(
                    action="analyze",
                    project_root=project_root,
                    task_id=task_id,
                    engine="gaussian",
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

    return _collect_and_parse_gaussian_log(arguments=arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, execute_requested=execute_requested, read_only_remote_collection=read_only_remote_collection, log_name=log_name, remote_workdir=remote_workdir, local_dir=local_dir, collect_arguments=collect_arguments, internal_authorization=internal_authorization, project_authorization=project_authorization, parser_tool=parser_tool, parser_backend=parser_backend, parser_detail=parser_detail, delegate=delegate, checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)


def _collect_and_parse_gaussian_log(*, arguments, project_root, task_id, workdir, backend, execute_requested, read_only_remote_collection, log_name, remote_workdir, local_dir, collect_arguments, internal_authorization, project_authorization, parser_tool, parser_backend, parser_detail, delegate, checksum_tool, download, resolve_source):
    """Preview collection or validate its source identity before invoking the log parser."""
    if not execute_requested:
        target_tool = (
            {
                "server": "remote-transfer",
                "tool": "remote_transfer_get",
                "arguments": {
                    "target": optional_string(arguments.get("target")),
                    "remote_path": posixpath.join(remote_workdir, log_name),
                    "local_path": str(local_dir / log_name),
                    "allowed_local_root": str(local_dir),
                },
            }
            if read_only_remote_collection
            else {
                "server": "remote-transfer",
                "tool": "remote_collect_gaussian_outputs",
                "arguments": collect_arguments,
            }
        )
        delegated = {
            "status": "planned",
            "call_status": "ok",
            "result_status": "planned",
            "result": {
                "status": "planned",
                "target_tool": target_tool,
                "collection_strategy": (
                    "per_file_remote_transfer"
                    if read_only_remote_collection
                    else "authorized_remote_archive"
                ),
            },
        }
        extra = (
            {"project_authorization": project_authorization}
            if project_authorization
            else {"internal_authorization": internal_authorization}
            if internal_authorization
            else None
        )
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=delegated,
            execution_allowed=True,
            execute_requested=False,
            extra=extra,
        )

    collect_delegated = (
        _project_facade_collect_gaussian_read_only_log(
            arguments=arguments,
            project_root=project_root,
            local_dir=local_dir,
            remote_workdir=remote_workdir,
            log_name=log_name,
        checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)
        if read_only_remote_collection
        else delegate(
            server="remote-transfer",
            tool="remote_collect_gaussian_outputs",
            arguments=collect_arguments,
        )
    )
    collection, collection_blockers = _project_facade_collect_gaussian_log(
        collect_delegated,
        project_root=project_root,
        local_dir=local_dir,
        log_name=log_name,
        remote_workdir=remote_workdir,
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
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=blocked,
            execution_allowed=False,
            execute_requested=execute_requested,
            extra={
                "gaussian_collection": collection,
                **(
                    {"project_authorization": project_authorization}
                    if project_authorization
                    else {"internal_authorization": internal_authorization}
                    if internal_authorization
                    else {}
                ),
            },
        )

    return _parse_collected_gaussian_log(arguments=arguments, project_root=project_root, task_id=task_id, workdir=workdir, backend=backend, execute_requested=execute_requested, collection=collection, internal_authorization=internal_authorization, project_authorization=project_authorization, parser_tool=parser_tool, parser_backend=parser_backend, parser_detail=parser_detail, delegate=delegate)


def _parse_collected_gaussian_log(*, arguments, project_root, task_id, workdir, backend, execute_requested, collection, internal_authorization, project_authorization, parser_tool, parser_backend, parser_detail, delegate):
    """Keep parser output and scientific assessment separate from successful log collection."""
    log_path = str(collection["artifacts"][0]["local_path"])
    parse_delegated = _project_facade_gaussian_parse_snapshot(
        Path(log_path),
        parser_tool=parser_tool,
        max_bytes=arguments.get("max_bytes"),
        collection=collection,
    delegate=delegate)
    if _project_facade_delegated_blocked(parse_delegated):
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=parse_delegated,
            execution_allowed=True,
            execute_requested=execute_requested,
            extra={
                "gaussian_collection": collection,
                **(
                    {"project_authorization": project_authorization}
                    if project_authorization
                    else {"internal_authorization": internal_authorization}
                    if internal_authorization
                    else {}
                ),
            },
        )
    analysis_result, scientific_warnings = _project_facade_gaussian_analysis_result(
        parse_delegated,
        parser_backend=parser_backend or "text_summary",
    )
    enriched = {
        **parse_delegated,
        "side_effects_executed": True,
        "result": {
            **_project_facade_result_payload(parse_delegated),
            **analysis_result,
            "scientific_warnings": scientific_warnings,
        },
    }
    return _project_facade_projection(
        action="analyze",
        project_root=project_root,
        task_id=task_id,
        engine="gaussian",
        workdir=workdir,
        backend=backend,
        delegated=enriched,
        execution_allowed=True,
        execute_requested=execute_requested,
        extra={
            "gaussian_collection": collection,
            "analysis_result": analysis_result,
            **parse_delegated.get("output_binding", {}),
            "analysis_feedback": _project_facade_gaussian_analysis_feedback(
                analysis_result,
                scientific_warnings=scientific_warnings,
            ),
            "parser_backend": parser_detail or "text log summary",
            **(
                {"project_authorization": project_authorization}
                if project_authorization
                else {"internal_authorization": internal_authorization}
                if internal_authorization
                else {}
            ),
        },
    )
