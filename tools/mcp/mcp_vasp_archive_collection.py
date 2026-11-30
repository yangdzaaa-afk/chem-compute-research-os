"""Historical VASP archive collection, authorization and byte identity."""
from __future__ import annotations

import posixpath
import re
import tarfile
import uuid
from pathlib import Path

from chem_mcp_shared import JsonDict, is_remote_sensitive_content_name
from mcp_archive_collection import safe_extract_tar as safe_extract_tar
from mcp_collection_files import _copy_local_collection_entries as _copy_local_collection_entries
from mcp_execution_ports import run_remote_process
from mcp_operation_values import file_sha256 as file_sha256
from mcp_operation_values import invalid_remote_artifact_pattern as invalid_remote_artifact_pattern
from mcp_operation_values import normalize_remote_path_text as normalize_remote_path_text
from mcp_operation_values import normalize_remote_target as normalize_remote_target
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import quote_linux as quote_linux
from mcp_operation_values import remote_path_under as remote_path_under
from mcp_remote_admission import admit_remote_mutation as admit_remote_mutation
from mcp_remote_admission import (
    canonical_remote_mutation_command as canonical_remote_mutation_command,
)
from mcp_remote_admission import remote_policy_block as remote_policy_block
from mcp_remote_admission import validate_remote_authorization as validate_remote_authorization
from mcp_transfer import _local_vasp_structure_path as _local_vasp_structure_path
from mcp_transfer_ports import remote_transfer_get, resolve_remote_transfer_source
from servers.authorization import (
    assert_no_reparse_path,
    path_in_scope,
    record_project_execution,
    validate_project_lease_scope,
)

VASP_COLLECT_DEFAULT_ARTIFACTS = [
    "OUTCAR",
    "OSZICAR",
    "CONTCAR",
    "vasprun.xml",
    "vasp.err",
    "XDATCAR",
    "DOSCAR",
    "EIGENVAL",
    "PROCAR",
]


def _collect_vasp_artifacts_after_authorization(
    arguments: JsonDict, *, authorization: JsonDict
) -> JsonDict:
    return remote_collect_vasp_artifacts(
        {
            **arguments,
            "_authorization_capability": _VASP_COLLECT_AUTHORIZATION_CAPABILITY,
            "_authorization_receipt": authorization,
        }
    )


_VASP_COLLECT_AUTHORIZATION_CAPABILITY = object()


_PROJECT_LEASE_AUTHORIZATION_CAPABILITY = object()


def remote_collect_vasp_artifacts(arguments: JsonDict) -> JsonDict:
    lease_path = optional_string(arguments.get("project_lease_path"))
    operation = optional_string(arguments.get("project_operation"))
    backend = str(arguments.get("backend") or "remote").lower()
    if backend == "local" or bool(arguments.get("dry_run")) or not (lease_path and operation):
        return _remote_collect_vasp_artifacts_impl(arguments)
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    authorization = validate_project_lease_scope(
        arguments,
        target=optional_string(arguments.get("target")),
        engine="vasp",
        operation=operation,
        remote_paths=[remote_workdir] if remote_workdir else [],
        resources=dict(arguments.get("resources") or {}),
    )
    requested_lease_id = optional_string(arguments.get("lease_id"))
    if requested_lease_id and requested_lease_id != optional_string(authorization.get("lease_id")):
        authorization = {
            **authorization,
            "status": "denied",
            "blockers": ["project_lease_identity_mismatch"],
        }
    if authorization.get("status") != "authorized":
        return {
            "status": "BLOCK",
            "backend": backend,
            "remote_workdir": remote_workdir,
            "blockers": authorization.get("blockers") or ["project_lease_required"],
            "authorization": authorization,
            "side_effect_level": "P4_remote_file_write",
            "can_promote_to_success": False,
        }
    record_arguments = {
        "project_lease_path": authorization["lease_path"],
        "lease_id": authorization["lease_id"],
        "project_root": arguments.get("project_root"),
        "run_id": str(arguments.get("run_id") or f"vasp.collect.{uuid.uuid4().hex}"),
        "operation": operation,
        "action": "remote_collect_vasp_artifacts",
        "engine": "vasp",
        "target": optional_string(arguments.get("target")),
        "task_path": remote_workdir,
        "remote_paths": [remote_workdir] if remote_workdir else [],
        "resources": dict(arguments.get("resources") or {}),
    }
    started = record_project_execution(
        {**record_arguments, "event": "started", "status": "started"}
    )
    if started.get("status") != "ok":
        return {
            "status": "BLOCK",
            "blockers": started.get("blockers") or ["execution_record_not_saved"],
            "authorization": started,
            "side_effect_level": "P4_remote_file_write",
            "can_promote_to_success": False,
        }
    try:
        result = _remote_collect_vasp_artifacts_impl(
            {
                **arguments,
                "_authorization_capability": _PROJECT_LEASE_AUTHORIZATION_CAPABILITY,
                "_project_lease_authorization": authorization,
            }
        )
    except Exception as exc:
        result = {
            "status": "failed",
            "blockers": ["remote_collection_failed"],
            "collection_error": type(exc).__name__,
        }
    execution_status = str(result.get("status") or "failed")
    result["execution_record"] = record_project_execution(
        {
            **record_arguments,
            "event": "completed" if execution_status in {"ok", "collected"} else "failed",
            "status": execution_status,
            "result_summary": execution_status,
        }
    )
    if result["execution_record"].get("status") != "ok":
        result["recording_error"] = "project_execution_record_not_saved"
        result["retry_permitted"] = False
    return result


def _remote_collect_vasp_artifacts_impl(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    remote_workdir = str(arguments["remote_workdir"])
    local_dir = Path(str(arguments["local_dir"])).resolve()
    artifact_names = [
        str(name) for name in arguments.get("artifact_names") or VASP_COLLECT_DEFAULT_ARTIFACTS
    ]
    if any(invalid_remote_artifact_pattern(name) for name in artifact_names):
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="invalid_artifact_pattern",
            artifact_names=artifact_names,
        )
    artifact_names = [posixpath.normpath(name.replace("\\", "/")) for name in artifact_names]
    if backend != "local":
        sensitive_artifact = next(
            (name for name in artifact_names if is_remote_sensitive_content_name(name)),
            None,
        )
        if sensitive_artifact:
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_sensitive_content_forbidden",
                artifact_name=sensitive_artifact,
            )
        if arguments.get("remote_temp_dir") is not None:
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_temp_dir_override_forbidden",
                remote_workdir=remote_workdir,
            )
    authorization = None
    path_scopes = []
    if backend != "local" and not arguments.get("dry_run"):
        admitted = _authorize_vasp_archive_source(
            arguments, backend=backend, remote_workdir=remote_workdir,
            local_dir=local_dir, artifact_names=artifact_names,
        )
        if isinstance(admitted, dict):
            return admitted
        remote_workdir, authorization, path_scopes = admitted
    local_dir.mkdir(parents=True, exist_ok=True)
    if backend == "local":
        return _collect_local_vasp_artifacts(backend, remote_workdir, local_dir, artifact_names)
    archive = local_dir / "remote_vasp_artifacts.tgz"
    archive_template = remote_workdir.rstrip("/") + "/.chem_compute_vasp_artifacts.XXXXXX"
    if arguments.get("dry_run"):
        return _preview_vasp_archive_collection(
            backend, remote_workdir, local_dir, artifact_names, archive_template,
        )
    listed = _list_vasp_archive_sources(
        arguments, backend=backend, remote_workdir=remote_workdir, local_dir=local_dir,
        artifact_names=artifact_names, authorization=authorization, path_scopes=path_scopes,
    )
    if isinstance(listed, dict):
        return listed
    list_result, existing_remote_artifacts, resolved_artifact_paths = listed
    packed = _pack_vasp_artifact_archive(
        arguments, remote_workdir=remote_workdir, archive_template=archive_template,
        existing_remote_artifacts=existing_remote_artifacts,
        resolved_artifact_paths=resolved_artifact_paths, artifact_names=artifact_names,
    )
    if isinstance(packed, dict):
        return packed
    pack_result, remote_archive, remote_paths = packed
    return _download_vasp_artifact_archive(
        arguments, backend=backend, local_dir=local_dir, archive=archive,
        existing_remote_artifacts=existing_remote_artifacts,
        list_result=list_result, pack_result=pack_result,
        remote_archive=remote_archive, remote_paths=remote_paths,
    )


def _authorize_vasp_archive_source(arguments, *, backend, remote_workdir, local_dir, artifact_names):
    capability = arguments.get("_authorization_capability")
    capability_authorization = arguments.get("_authorization_receipt")
    project_lease_authorization = arguments.get("_project_lease_authorization")
    if (
        capability is _PROJECT_LEASE_AUTHORIZATION_CAPABILITY
        and isinstance(project_lease_authorization, dict)
    ):
        authorization = dict(project_lease_authorization)
        authorization.setdefault("path_scopes", [str(authorization.get("remote_root") or "")])
        authorization["artifact_request"] = artifact_names
    elif optional_string(arguments.get("project_lease_path")) and optional_string(
        arguments.get("project_operation")
    ):
        authorization = validate_project_lease_scope(
            arguments,
            target=optional_string(arguments.get("target")),
            engine=optional_string(arguments.get("project_engine")) or "vasp",
            operation=str(arguments["project_operation"]),
            remote_paths=[remote_workdir],
            resources=dict(arguments.get("resources") or {}),
            expected_artifacts=artifact_names,
        )
        authorization.setdefault("path_scopes", [str(authorization.get("remote_root") or "")])
        authorization["artifact_request"] = artifact_names
    elif capability is _VASP_COLLECT_AUTHORIZATION_CAPABILITY and isinstance(
        capability_authorization, dict
    ):
        authorization = dict(capability_authorization)
        requested_paths = [
            normalize_remote_path_text(str(path))
            for path in authorization.get("requested_paths") or []
        ]
        artifact_request = [str(name) for name in authorization.get("artifact_request") or []]
        capability_valid = (
            authorization.get("status") == "authorized"
            and normalize_remote_path_text(remote_workdir) in requested_paths
            and all(name in artifact_request for name in artifact_names)
            and normalize_remote_target(optional_string(authorization.get("target")))
            == normalize_remote_target(optional_string(arguments.get("target")))
        )
        if not capability_valid:
            authorization = {
                **authorization,
                "status": "denied",
                "blockers": ["authorization_capability_scope_mismatch"],
            }
    else:
        authorization = validate_remote_authorization(
            arguments, action="collect_vasp_artifacts"
        )
    if authorization.get("status") != "authorized":
        blockers = list(authorization.get("blockers") or [])
        if not blockers:
            blockers.append("authorization_ticket_required")
        return {
            "status": "BLOCK",
            "backend": backend,
            "remote_workdir": remote_workdir,
            "local_dir": str(local_dir),
            "blockers": blockers,
            "authorization": authorization,
            "side_effect_level": "P4_remote_file_write",
            "can_promote_to_success": False,
        }
    workdir_result = resolve_remote_transfer_source(
        optional_string(arguments.get("target")),
        remote_workdir,
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        scan_descendants=False,
    )
    if workdir_result.get("status") != "completed" or not workdir_result.get("path"):
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="remote_workdir_resolution_failed",
            requested_remote_path=remote_workdir,
            resolve_result=workdir_result,
        )
    resolved_workdir = str(workdir_result["path"])
    path_scopes = [str(scope) for scope in authorization.get("path_scopes") or []]
    if not any(path_in_scope(resolved_workdir, scope) for scope in path_scopes):
        return remote_policy_block(
            failure_class="authorization_required",
            blocker="authorization_remote_path_out_of_scope",
            requested_remote_path=remote_workdir,
            resolved_remote_path=resolved_workdir,
            authorization=authorization,
        )
    authorization = {
        **authorization,
        "resolved_paths": [resolved_workdir],
        "resolved_scope_validation": "authorized",
    }
    remote_workdir = resolved_workdir
    return remote_workdir, authorization, path_scopes


def _collect_local_vasp_artifacts(backend, remote_workdir, local_dir, artifact_names):
    source = Path(remote_workdir).resolve()
    artifacts = []
    present: dict[str, bool] = {}
    try:
        for name in artifact_names:
            assert_no_reparse_path(source, source / name)
            present[name] = (source / name).exists()
        _copy_local_collection_entries(
            (
                (
                    source / name,
                    _local_vasp_structure_path(local_dir / name)
                    if (source / name).is_file()
                    else local_dir / name,
                )
                for name in artifact_names
                if present[name]
            ),
            source_root=source,
            destination_root=local_dir,
            rename_vasp_structures=True,
        )
    except (OSError, ValueError) as exc:
        return {
            "status": "failed",
            "backend": backend,
            "blockers": [
                "local_destination_exists"
                if isinstance(exc, FileExistsError)
                else "local_collection_failed"
            ],
            "collection_error": type(exc).__name__,
            "remote_workdir": str(source),
            "local_dir": str(local_dir),
            "artifacts": [],
        }
    for name in artifact_names:
        src = source / name
        dst = (
            _local_vasp_structure_path(local_dir / name)
            if present[name] and src.is_file()
            else local_dir / name
        )
        exists = present[name] and dst.exists()
        artifacts.append(
            {
                "name": name,
                "source": str(src),
                "path": str(dst),
                "exists": exists,
                "sha256": file_sha256(dst) if exists and dst.is_file() else None,
            }
        )
    return {
        "status": "ok" if any(present.values()) else "failed",
        "backend": backend,
        "remote_workdir": str(source),
        "local_dir": str(local_dir),
        "artifacts": artifacts,
        "blockers": [] if any(present.values()) else ["missing_outputs"],
    }


def _preview_vasp_archive_collection(backend, remote_workdir, local_dir, artifact_names, archive_template):
    requested_artifacts = [name for name in artifact_names]
    remote_paths_preview = " ".join(quote_linux(name) for name in requested_artifacts)
    pack_command_preview = "\n".join(
        [
            "set -e",
            f"archive=$(mktemp {quote_linux(archive_template)})",
            f"cd {quote_linux(remote_workdir)}",
            f'tar -czf "$archive" {remote_paths_preview}',
            'printf "%s\\n" "$archive"',
        ]
    )
    return {
        "status": "dry_run",
        "backend": backend,
        "remote_workdir": remote_workdir,
        "local_dir": str(local_dir),
        "artifacts": [
            {"name": name, "source": f"{remote_workdir.rstrip('/')}/{name}"}
            for name in requested_artifacts
        ],
        "remote_archive_strategy": "mktemp_cleanup",
        "remote_archive_template": archive_template,
        "would_cleanup_remote_archive": True,
        "would_write_workdir_archive": remote_path_under(remote_workdir, remote_workdir),
        "list_command_preview": None,
        "pack_command_preview": "bash -lc " + quote_linux(pack_command_preview),
    }


def _list_vasp_archive_sources(arguments, *, backend, remote_workdir, local_dir, artifact_names, authorization, path_scopes):
    list_command = "\n".join(
        [
            "set -e",
            f"cd {quote_linux(remote_workdir)}",
            "for p in "
            + " ".join(quote_linux(name) for name in artifact_names)
            + '; do [ -e "$p" ] && printf \'%s\\n\' "$p"; done',
        ]
    )
    list_result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(list_command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-list-vasp-artifacts",
        side_effect_level="P3_remote_read",
    )
    existing_remote_artifacts = [
        line.strip() for line in str(list_result.get("stdout") or "").splitlines() if line.strip()
    ]
    unexpected_artifact = next(
        (
            name
            for name in existing_remote_artifacts
            if name not in artifact_names or invalid_remote_artifact_pattern(name)
        ),
        None,
    )
    if unexpected_artifact:
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="remote_artifact_listing_invalid",
            artifact_name=unexpected_artifact,
            list_result=list_result,
        )
    if not existing_remote_artifacts:
        return {
            "status": "missing_input",
            "backend": backend,
            "remote_workdir": remote_workdir,
            "local_dir": str(local_dir),
            "artifacts": [],
            "list_result": list_result,
        }
    resolved_artifact_paths: list[str] = []
    for name in existing_remote_artifacts:
        requested_artifact_path = posixpath.join(remote_workdir, name)
        artifact_result = resolve_remote_transfer_source(
            optional_string(arguments.get("target")),
            requested_artifact_path,
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        )
        if artifact_result.get("status") != "completed" or not artifact_result.get("path"):
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_artifact_resolution_failed",
                artifact_name=name,
                requested_remote_path=requested_artifact_path,
                resolve_result=artifact_result,
            )
        resolved_artifact_path = str(artifact_result["path"])
        if not remote_path_under(
            resolved_artifact_path, remote_workdir
        ) or is_remote_sensitive_content_name(resolved_artifact_path):
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_artifact_outside_workdir",
                artifact_name=name,
                requested_remote_path=requested_artifact_path,
                resolved_remote_path=resolved_artifact_path,
            )
        if not any(path_in_scope(resolved_artifact_path, scope) for scope in path_scopes):
            return remote_policy_block(
                failure_class="authorization_required",
                blocker="authorization_remote_path_out_of_scope",
                artifact_name=name,
                resolved_remote_path=resolved_artifact_path,
                authorization=authorization,
            )
        resolved_artifact_paths.append(resolved_artifact_path)
    return list_result, existing_remote_artifacts, resolved_artifact_paths


def _pack_vasp_artifact_archive(arguments, *, remote_workdir, archive_template, existing_remote_artifacts, resolved_artifact_paths, artifact_names):
    remote_paths = " ".join(quote_linux(name) for name in existing_remote_artifacts)
    pack_command = "\n".join(
        [
            "set -e",
            f"archive=$(mktemp {quote_linux(archive_template)})",
            f"cd {quote_linux(remote_workdir)}",
            f'tar -czf "$archive" {remote_paths}',
            'printf "%s\\n" "$archive"',
        ]
    )
    if optional_string(arguments.get("project_lease_path")) and optional_string(
        arguments.get("project_operation")
    ):
        pack_block, _pack_authorization = admit_remote_mutation(
            arguments,
            action="remote_collect_vasp_artifacts",
            command_candidate=canonical_remote_mutation_command(
                "remote_collect_vasp_artifacts",
                target=optional_string(arguments.get("target")),
                remote_workdir=remote_workdir,
                artifacts=existing_remote_artifacts,
                operation=optional_string(arguments.get("project_operation")),
            ),
            target=normalize_remote_target(optional_string(arguments.get("target"))),
            remote_paths=[remote_workdir, *resolved_artifact_paths],
            timeout_seconds=int(arguments.get("timeout_seconds") or 600),
            expected_artifacts=artifact_names,
            side_effect_level="P4_remote_file_write",
        )
    else:
        pack_block = None
    if pack_block:
        return pack_block
    pack_result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(pack_command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 600),
        expected_outputs=[],
        tool_id="remote-pack-vasp-artifacts",
        side_effect_level="P4_remote_file_write",
    )
    if pack_result.get("status") != "completed":
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_pack_failed",
            pack_result=pack_result,
        )
    remote_archive_path = str(pack_result.get("stdout") or "").strip().splitlines()[-1:]
    remote_archive = remote_archive_path[0] if remote_archive_path else ""
    if not remote_archive:
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_missing",
            pack_result=pack_result,
        )
    if not remote_path_under(remote_archive, remote_workdir):
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_path_outside_workdir",
            remote_archive_path=remote_archive,
            remote_workdir=remote_workdir,
            pack_result=pack_result,
        )
    if (
        re.fullmatch(
            r"\.chem_compute_vasp_artifacts\.[A-Za-z0-9]+",
            posixpath.basename(remote_archive),
        )
        is None
    ):
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_name_invalid",
            remote_archive_path=remote_archive,
            pack_result=pack_result,
        )
    archive_result = resolve_remote_transfer_source(
        optional_string(arguments.get("target")),
        remote_archive,
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        scan_descendants=False,
    )
    if archive_result.get("status") != "completed" or not archive_result.get("path"):
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_resolution_failed",
            remote_archive_path=remote_archive,
            resolve_result=archive_result,
        )
    resolved_remote_archive = str(archive_result["path"])
    if (
        not remote_path_under(resolved_remote_archive, remote_workdir)
        or re.fullmatch(
            r"\.chem_compute_vasp_artifacts\.[A-Za-z0-9]+",
            posixpath.basename(resolved_remote_archive),
        )
        is None
    ):
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_path_outside_workdir",
            remote_archive_path=remote_archive,
            resolved_remote_archive_path=resolved_remote_archive,
            remote_workdir=remote_workdir,
        )
    remote_archive = resolved_remote_archive
    return pack_result, remote_archive, remote_paths


def _download_vasp_artifact_archive(arguments, *, backend, local_dir, archive, existing_remote_artifacts, list_result, pack_result, remote_archive, remote_paths):
    get_result = remote_transfer_get(
        {
            "target": arguments.get("target"),
            "remote_path": remote_archive,
            "local_path": str(archive),
            "allowed_local_root": str(local_dir),
            "method": "scp",
            "timeout_seconds": arguments.get("timeout_seconds") or 600,
        }
    )
    if optional_string(arguments.get("project_lease_path")) and optional_string(
        arguments.get("project_operation")
    ):
        cleanup_block, _cleanup_authorization = admit_remote_mutation(
            arguments,
            action="remote_collect_vasp_artifacts",
            command_candidate=canonical_remote_mutation_command(
                "remote_collect_vasp_artifacts_cleanup", remote_archive=remote_archive
            ),
            target=normalize_remote_target(optional_string(arguments.get("target"))),
            remote_paths=[remote_archive],
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_artifacts=[],
            side_effect_level="P4_remote_file_write",
        )
    else:
        cleanup_block = None
    if cleanup_block:
        return cleanup_block
    cleanup_result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(f"rm -f {quote_linux(remote_archive)}"),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-cleanup-vasp-artifact-archive",
        side_effect_level="P4_remote_file_write",
    )
    if get_result.get("status") != "completed" or not archive.is_file():
        return {
            "status": "failed",
            "backend": backend,
            "blockers": (
                list(get_result.get("blockers") or ["remote_archive_download_failed"])
                if get_result.get("status") != "completed"
                else ["downloaded_archive_missing"]
            ),
            "list_result": list_result,
            "pack_result": pack_result,
            "get_result": get_result,
            "cleanup_result": cleanup_result,
            "remote_paths": remote_paths,
            "remote_archive_path": remote_archive,
            "remote_archive_strategy": "mktemp_cleanup",
            "archive_path": str(archive),
            "artifacts": [],
        }
    artifacts = []
    try:
        with tarfile.open(archive, "r:gz") as handle:
            safe_extract_tar(
                handle,
                local_dir,
                expected_paths=existing_remote_artifacts,
                reserved_names=(archive.name,),
                rename_vasp_structures=True,
            )
        for name in existing_remote_artifacts:
            path = _local_vasp_structure_path(local_dir / name)
            artifacts.append(
                {
                    "name": name,
                    "path": str(path),
                    "exists": path.exists(),
                    "sha256": file_sha256(path) if path.exists() and path.is_file() else None,
                }
            )
    except (OSError, ValueError, EOFError, tarfile.TarError) as exc:
        return {
            "status": "failed",
            "backend": backend,
            "blockers": [
                "local_destination_exists"
                if isinstance(exc, FileExistsError)
                else "archive_extraction_failed"
            ],
            "extraction_error": type(exc).__name__,
            "list_result": list_result,
            "pack_result": pack_result,
            "get_result": get_result,
            "cleanup_result": cleanup_result,
            "remote_paths": remote_paths,
            "remote_archive_path": remote_archive,
            "remote_archive_strategy": "mktemp_cleanup",
            "archive_path": str(archive),
            "artifacts": [],
        }
    return {
        "status": "ok" if get_result.get("status") == "completed" else "failed",
        "backend": backend,
        "list_result": list_result,
        "pack_result": pack_result,
        "get_result": get_result,
        "cleanup_result": cleanup_result,
        "remote_paths": remote_paths,
        "remote_archive_path": remote_archive,
        "remote_archive_strategy": "mktemp_cleanup",
        "archive_path": str(archive),
        "artifacts": artifacts,
    }
