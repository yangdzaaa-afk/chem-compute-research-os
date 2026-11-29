"""File upload download and checksum operations with injected process ports."""

from __future__ import annotations

import posixpath
import shutil
import subprocess
import tempfile
from pathlib import Path

from chem_mcp_shared import (
    REMOTE_PROJECT_ROOT,
    JsonDict,
    is_remote_sensitive_content_name,
    remote_project_root_for_target,
    remote_read_path_blocker,
)
from mcp_operation_values import (
    local_checksum,
    local_command_path,
    normalize_remote_target,
    optional_string,
    quote_linux,
    quote_linux_args,
    remote_path_under,
)
from mcp_paths import PROJECT_ROOT as PROJECT_ROOT
from mcp_remote_admission import (
    admit_remote_mutation,
    canonical_remote_mutation_command,
    remote_policy_block,
)
from mcp_transfer_paths import (
    _RemoteTransferPutReceipt,
    msys_path_if_windows,
    remote_transfer_reference_path,
    remote_transfer_reference_paths,
    resolve_remote_transfer_destination,
    resolve_remote_transfer_source,
    rsync_remote_shell_args,
    rsync_remote_target,
    sftp_batch_path,
    sftp_batch_remote_paths,
)


def _execute_remote_transfer_put(
    receipt: _RemoteTransferPutReceipt, *, process_executor
) -> JsonDict:
    stdin_text: str | None = None
    if receipt.method == "scp":
        command = [
            local_command_path("scp"),
            "-r",
            receipt.local_path,
            f"{receipt.target}:{receipt.resolved_remote_path}",
        ]
    elif receipt.method == "sftp":
        command = [local_command_path("sftp"), "-b", "-", receipt.target]
        stdin_text = (
            f"put -r {sftp_batch_path(receipt.local_path)} "
            f"{sftp_batch_path(receipt.resolved_remote_path)}\n"
        )
    elif receipt.method == "rsync":
        command = [
            local_command_path("rsync"),
            "-avz",
            *rsync_remote_shell_args(receipt.target),
            msys_path_if_windows(receipt.local_path),
            f"{rsync_remote_target(receipt.target)}:{receipt.resolved_remote_path}",
        ]
    elif receipt.method == "rclone":
        command = [
            local_command_path("rclone"),
            "copy",
            receipt.local_path,
            f"{receipt.target}:{receipt.resolved_remote_path}",
        ]
    else:
        raise ValueError(f"unsupported transfer put method: {receipt.method}")
    result = process_executor(
        command=command,
        workdir=str(PROJECT_ROOT),
        timeout_seconds=receipt.timeout_seconds,
        expected_outputs=[],
        tool_id=receipt.method,
        env_id="remote-transfer",
        side_effect_level="P4_remote_file_write",
        stdin_text=stdin_text,
        qualification_boundary=(
            "remote transfer result only; not artifact promotion or final scientific success"
        ),
    )
    return {
        **result,
        "requested_remote_path": receipt.requested_remote_path,
        "resolved_remote_path": receipt.resolved_remote_path,
        "remote_destination_guard": "PASS",
        "expected_remote_artifacts": list(receipt.expected_artifacts),
        "authorization": receipt.authorization,
    }


def _copy_new_download_file(source: str, destination: str) -> str:
    """Publish without replacing a file created while the transfer was in flight."""
    with open(source, "rb") as reader, open(destination, "xb") as writer:
        shutil.copyfileobj(reader, writer)
    return destination


def _local_vasp_structure_path(path: Path) -> Path:
    if path.name in {"POSCAR", "CONTCAR"}:
        return path.with_name(f"{path.name}.vasp")
    return path


def remote_transfer_get(arguments: JsonDict, *, process_executor, remote_executor) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    requested_remote_path = str(arguments["remote_path"])
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    # Resolve the namespace from the selected SSH target.  The legacy single
    # root remains an explicit fallback, but a configured target mapping wins.
    configured_root, root_error = remote_project_root_for_target(
        target, fallback_root=REMOTE_PROJECT_ROOT
    )
    transfer_root = optional_string(arguments.get("remote_root")) or configured_root
    if not transfer_root:
        return {
            "status": "BLOCK",
            "failure_class": "remote_read_policy",
            "blockers": [root_error or "remote_root_not_configured"],
            "target": target,
            "requested_remote_path": requested_remote_path,
            "configuration_hint": "Set CHEM_REMOTE_PROJECT_ROOTS for this target or pass remote_root.",
            "can_promote_to_success": False,
        }
    blocker = remote_read_path_blocker(requested_remote_path, remote_root=transfer_root)
    if not blocker and is_remote_sensitive_content_name(requested_remote_path):
        blocker = "remote_sensitive_content_forbidden"
    if blocker:
        return {
            "status": "BLOCK",
            "failure_class": "remote_read_policy",
            "blockers": [blocker],
            "requested_remote_path": requested_remote_path,
            "can_promote_to_success": False,
        }
    allowed_root_value = optional_string(arguments.get("allowed_local_root"))
    if not allowed_root_value:
        return {
            "status": "BLOCK",
            "failure_class": "local_write_policy",
            "blockers": ["allowed_local_root_required"],
            "can_promote_to_success": False,
        }
    try:
        allowed_local_root = Path(allowed_root_value).expanduser().resolve(strict=True)
    except OSError:
        return {
            "status": "BLOCK",
            "failure_class": "local_write_policy",
            "blockers": ["allowed_local_root_invalid"],
            "allowed_local_root": allowed_root_value,
            "can_promote_to_success": False,
        }
    if not allowed_local_root.is_dir():
        return {
            "status": "BLOCK",
            "failure_class": "local_write_policy",
            "blockers": ["allowed_local_root_invalid"],
            "allowed_local_root": str(allowed_local_root),
            "can_promote_to_success": False,
        }
    requested_local_path = Path(str(arguments["local_path"])).expanduser()
    remote_name = posixpath.basename(requested_remote_path.rstrip("/"))
    # Project collection keeps native filenames for engine parsers and recovery.
    # Standalone structure downloads retain their existing viewer extension.
    if remote_name in {"POSCAR", "CONTCAR"} and arguments.get("_preserve_vasp_runtime_name") is not True:
        requested_local_path = requested_local_path.with_name(f"{remote_name}.vasp")
    if not requested_local_path.is_absolute():
        requested_local_path = allowed_local_root / requested_local_path
    if requested_local_path.exists() or requested_local_path.is_symlink():
        return {
            "status": "BLOCK",
            "failure_class": "local_write_policy",
            "blockers": ["local_destination_exists"],
            "can_promote_to_success": False,
        }
    local_path_object = requested_local_path.resolve(strict=False)
    local_parent = local_path_object.parent.resolve(strict=False)
    try:
        local_path_object.relative_to(allowed_local_root)
        local_parent.relative_to(allowed_local_root)
    except ValueError:
        return {
            "status": "BLOCK",
            "failure_class": "local_write_policy",
            "blockers": ["local_destination_outside_allowed_root"],
            "local_path": str(local_path_object),
            "allowed_local_root": str(allowed_local_root),
            "can_promote_to_success": False,
        }
    resolve_result = resolve_remote_transfer_source(
        target,
        requested_remote_path,
        timeout_seconds=timeout_seconds,
        remote_root=transfer_root,
        **({"max_file_bytes": arguments["max_bytes"]} if "max_bytes" in arguments else {}),
        process_executor=process_executor,
        remote_executor=remote_executor,
    )
    if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
        return {
            "status": "BLOCK",
            "failure_class": "remote_read_policy",
            "blockers": ["remote_source_resolution_failed"],
            "requested_remote_path": requested_remote_path,
            "resolve_result": resolve_result,
            "can_promote_to_success": False,
        }
    remote_path = str(resolve_result["path"])
    blocker = remote_read_path_blocker(remote_path, remote_root=transfer_root)
    if not blocker and is_remote_sensitive_content_name(remote_path):
        blocker = "remote_sensitive_content_forbidden"
    if blocker:
        return {
            "status": "BLOCK",
            "failure_class": "remote_read_policy",
            "blockers": [blocker],
            "requested_remote_path": requested_remote_path,
            "resolved_remote_path": remote_path,
            "can_promote_to_success": False,
        }
    final_path = str(local_path_object)
    method = str(arguments.get("method") or "scp").lower()
    if method not in {"scp", "sftp", "rsync", "rclone"}:
        raise ValueError(f"unsupported transfer get method: {method}")
    if bool(arguments.get("create_parents")):
        local_parent.mkdir(parents=True, exist_ok=True)
    staging_root = Path(tempfile.mkdtemp(prefix=".chem-download-", dir=local_parent))
    staged_path = staging_root / local_path_object.name
    local_path = str(staged_path)
    stdin_text: str | None = None
    if method == "scp":
        command = [local_command_path("scp"), "-r"]
        if arguments.get("_scp_compress") is True:
            command.append("-C")
        command.extend([f"{target}:{remote_path}", local_path])
    elif method == "sftp":
        command = [local_command_path("sftp"), "-b", "-", target]
        stdin_text = f"get -r {sftp_batch_path(remote_path)} {sftp_batch_path(local_path)}\n"
    elif method == "rsync":
        command = [
            local_command_path("rsync"),
            "-avz",
            *rsync_remote_shell_args(target),
            f"{rsync_remote_target(target)}:{remote_path}",
            msys_path_if_windows(local_path),
        ]
    elif method == "rclone":
        command = [local_command_path("rclone"), "copy", f"{target}:{remote_path}", local_path]
    else:
        raise ValueError(f"unsupported transfer get method: {method}")
    try:
        result = process_executor(
            command=command,
            workdir=str(PROJECT_ROOT),
            timeout_seconds=timeout_seconds,
            expected_outputs=[
                local_path,
                *[str(path) for path in arguments.get("expected_outputs") or []],
            ],
            tool_id=method,
            env_id="remote-transfer",
            side_effect_level="P3_transfer_or_remote",
            stdin_text=stdin_text,
            qualification_boundary="remote transfer result only; not artifact promotion or final scientific success",
        )
    except subprocess.TimeoutExpired:
        result = {
            "status": "timeout",
            "blockers": ["download_timeout"],
            "timeout_seconds": timeout_seconds,
            "artifacts": [],
            "can_promote_to_success": False,
        }
    if result.get("status") == "completed":
        try:
            if staged_path.is_symlink() or (
                staged_path.is_dir() and any(item.is_symlink() for item in staged_path.rglob("*"))
            ):
                raise ValueError("download_symlink_forbidden")
            if "max_bytes" in arguments and (
                not staged_path.is_file() or staged_path.stat().st_size > arguments["max_bytes"]
            ):
                raise ValueError("download_file_too_large")
            if local_path_object.parent.resolve() != local_parent:
                raise ValueError("local_destination_parent_changed")
            if staged_path.is_dir():
                shutil.copytree(
                    staged_path, local_path_object, copy_function=_copy_new_download_file
                )
            else:
                _copy_new_download_file(str(staged_path), final_path)
        except (OSError, ValueError) as exc:
            return {
                **result,
                "status": "BLOCK",
                "blockers": [
                    "local_destination_exists"
                    if isinstance(exc, FileExistsError)
                    else "download_publish_failed"
                ],
                "local_path": final_path,
                "staging_path": str(staging_root),
                "publication_error": type(exc).__name__,
                "can_promote_to_success": False,
            }

        def cleanup_missing_entry(_function, path, error):
            # On ExFAT, deleting a file can also remove its AppleDouble entry
            # after Python 3.12's rmtree has enumerated the directory. Only an
            # already-missing child is harmless; retain other cleanup errors.
            if not isinstance(error, FileNotFoundError) or Path(path) == staging_root:
                raise error

        shutil.rmtree(staging_root, onexc=cleanup_missing_entry)
        result["artifacts"] = [
            {
                "path": final_path,
                "exists": True,
                "size": local_path_object.stat().st_size if local_path_object.is_file() else None,
            }
        ]
    return {
        **result,
        "requested_remote_path": requested_remote_path,
        "resolved_remote_path": remote_path,
        "local_path": final_path,
        "staging_path": str(staging_root) if result.get("status") != "completed" else None,
        "allowed_local_root": str(allowed_local_root),
        "remote_source_guard": "PASS",
        "local_destination_guard": "PASS",
    }


def remote_transfer_put(arguments: JsonDict, *, process_executor, remote_executor) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    requested_local_path = Path(str(arguments["local_path"])).expanduser()
    if not requested_local_path.is_absolute():
        requested_local_path = PROJECT_ROOT / requested_local_path
    local_path = str(requested_local_path.resolve())
    requested_remote_path = str(arguments["remote_path"])
    local_name = Path(local_path).name
    remote_name = posixpath.basename(requested_remote_path.rstrip("/"))
    if local_name in {"POSCAR.vasp", "CONTCAR.vasp"}:
        canonical_name = local_name.removesuffix(".vasp")
        if requested_remote_path.endswith("/"):
            requested_remote_path = posixpath.join(requested_remote_path, canonical_name)
        elif remote_name in {local_name, canonical_name}:
            requested_remote_path = posixpath.join(
                posixpath.dirname(requested_remote_path), canonical_name
            )
    method = str(arguments.get("method") or "scp").lower()
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    expected_artifacts = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    configured_root, root_error = remote_project_root_for_target(
        target, fallback_root=REMOTE_PROJECT_ROOT
    )
    transfer_root = optional_string(arguments.get("remote_root")) or configured_root
    if not transfer_root:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=root_error or "remote_root_not_configured",
            requested_remote_path=requested_remote_path,
        )
    path_blocker = remote_read_path_blocker(requested_remote_path, remote_root=transfer_root)
    if path_blocker:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=path_blocker,
            requested_remote_path=requested_remote_path,
        )
    candidate = canonical_remote_mutation_command(
        "remote_transfer_put",
        target=target,
        method=method,
        local_path=local_path,
        remote_path=requested_remote_path,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_transfer_put",
        command_candidate=candidate,
        target=target,
        remote_paths=[requested_remote_path],
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return block
    resolve_result = resolve_remote_transfer_destination(
        target,
        requested_remote_path,
        timeout_seconds=timeout_seconds,
        remote_root=transfer_root,
        process_executor=process_executor,
        remote_executor=remote_executor,
    )
    if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker="remote_destination_resolution_failed",
            requested_remote_path=requested_remote_path,
            resolve_result=resolve_result,
        )
    remote_path = str(resolve_result["path"])
    path_blocker = remote_read_path_blocker(remote_path, remote_root=transfer_root)
    if path_blocker:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=path_blocker,
            requested_remote_path=requested_remote_path,
            resolved_remote_path=remote_path,
        )
    resolved_block, _resolved_authorization = admit_remote_mutation(
        arguments,
        action="remote_transfer_put",
        command_candidate=candidate,
        target=target,
        remote_paths=[remote_path],
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if resolved_block:
        return resolved_block
    return _execute_remote_transfer_put(
        _RemoteTransferPutReceipt(
            target=target,
            local_path=local_path,
            requested_remote_path=requested_remote_path,
            resolved_remote_path=remote_path,
            method=method,
            timeout_seconds=timeout_seconds,
            expected_artifacts=tuple(expected_artifacts),
            authorization=_resolved_authorization,
        ),
        process_executor=process_executor,
    )


def remote_rsync(arguments: JsonDict, *, process_executor) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    args = [str(arg) for arg in arguments.get("args") or ["-avz"]]
    raw_workdir = optional_string(arguments.get("workdir"))
    workdir = str(Path(raw_workdir).expanduser().resolve()) if raw_workdir else None
    raw_source = str(arguments["source"])
    raw_destination = str(arguments["destination"])
    remote_paths, path_blocker = remote_transfer_reference_paths(
        [raw_source, raw_destination], target=target
    )
    if path_blocker:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=path_blocker,
            source=raw_source,
            destination=raw_destination,
        )
    remote_source_path, _source_blocker = remote_transfer_reference_path(raw_source, target=target)
    if remote_source_path and is_remote_sensitive_content_name(remote_source_path):
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="remote_sensitive_content_forbidden",
            remote_source_path=remote_source_path,
        )
    if remote_source_path:
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="generic_remote_read_requires_remote_transfer_get",
            remote_source_path=remote_source_path,
        )

    def canonical_local_or_remote(value: str) -> str:
        remote_path, _blocker = remote_transfer_reference_path(value, target=target)
        if remote_path:
            return value
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = Path(workdir or PROJECT_ROOT) / path
        return str(path.resolve())

    source = canonical_local_or_remote(raw_source)
    destination = canonical_local_or_remote(raw_destination)
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    expected_artifacts = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    candidate = canonical_remote_mutation_command(
        "remote_rsync",
        target=target,
        source=source,
        destination=destination,
        args=args,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_rsync",
        command_candidate=candidate,
        target=target,
        remote_paths=remote_paths,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return block
    command = [
        local_command_path("rsync"),
        *args,
        msys_path_if_windows(source),
        msys_path_if_windows(destination),
    ]
    return process_executor(
        command=command,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_artifacts,
        tool_id="rsync",
        env_id="remote-transfer",
        side_effect_level="P4_remote_file_write",
        qualification_boundary="rsync transfer result only; not artifact promotion or final scientific success",
    )


def remote_sftp_batch(arguments: JsonDict, *, process_executor) -> JsonDict:
    batch_lines = [str(line) for line in arguments["batch_lines"]]
    if not batch_lines:
        raise ValueError("batch_lines must not be empty")
    if any("\n" in line or "\r" in line for line in batch_lines):
        raise ValueError("sftp batch lines must not contain embedded newlines")
    target = normalize_remote_target(optional_string(arguments.get("target")))
    configured_root, root_error = remote_project_root_for_target(
        target,
        fallback_root=REMOTE_PROJECT_ROOT,
    )
    remote_root = optional_string(arguments.get("remote_root")) or configured_root
    if not remote_root:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=root_error or "remote_root_not_configured",
        )
    remote_paths, path_blocker = sftp_batch_remote_paths(batch_lines, remote_root=remote_root)
    if path_blocker:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=path_blocker,
            batch_lines=batch_lines,
        )
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    expected_artifacts = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    candidate = canonical_remote_mutation_command(
        "remote_sftp_batch",
        target=target,
        batch_lines=batch_lines,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_sftp_batch",
        command_candidate=candidate,
        target=target,
        remote_paths=remote_paths,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return block
    return process_executor(
        command=[local_command_path("sftp"), "-b", "-", target],
        workdir=str(PROJECT_ROOT),
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_artifacts,
        tool_id="sftp",
        env_id="remote-transfer",
        side_effect_level="P4_remote_file_write",
        stdin_text="\n".join(batch_lines) + "\n",
        qualification_boundary="sftp batch result only; not artifact promotion or final scientific success",
    )


def remote_rclone(arguments: JsonDict, *, process_executor) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    subcommand = str(arguments["subcommand"]).lower()
    one_path_commands = {"ls", "lsd", "lsf", "size", "mkdir"}
    two_path_commands = {"copy", "copyto", "sync", "move", "moveto", "check"}
    allowed = one_path_commands | two_path_commands
    if subcommand not in allowed:
        raise ValueError(f"unsupported rclone subcommand: {subcommand}")
    args = [str(arg) for arg in arguments.get("args") or []]
    raw_source = optional_string(arguments.get("source"))
    raw_destination = optional_string(arguments.get("destination"))
    raw_workdir = optional_string(arguments.get("workdir"))
    workdir = str(Path(raw_workdir).expanduser().resolve()) if raw_workdir else None

    def canonical_local_or_remote(value: str | None) -> str | None:
        if value is None:
            return None
        remote_path, _blocker = remote_transfer_reference_path(value, target=target)
        if remote_path:
            return value
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = Path(workdir or PROJECT_ROOT) / path
        return str(path.resolve())

    source = canonical_local_or_remote(raw_source)
    destination = canonical_local_or_remote(raw_destination)
    if subcommand in one_path_commands:
        if not source:
            raise ValueError(f"rclone {subcommand} requires source")
    else:
        if not source or not destination:
            raise ValueError(f"rclone {subcommand} requires source and destination")
    remote_paths, path_blocker = remote_transfer_reference_paths(
        [value for value in [raw_source, raw_destination] if value],
        target=target,
    )
    if path_blocker:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=path_blocker,
            source=raw_source,
            destination=raw_destination,
        )
    if raw_source:
        remote_source_path, _source_blocker = remote_transfer_reference_path(
            raw_source, target=target
        )
        if remote_source_path and is_remote_sensitive_content_name(remote_source_path):
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_sensitive_content_forbidden",
                remote_source_path=remote_source_path,
            )
        if remote_source_path:
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="generic_remote_read_requires_remote_transfer_get",
                remote_source_path=remote_source_path,
            )
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    expected_artifacts = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    candidate = canonical_remote_mutation_command(
        "remote_rclone",
        target=target,
        subcommand=subcommand,
        source=source,
        destination=destination,
        args=args,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_rclone",
        command_candidate=candidate,
        target=target,
        remote_paths=remote_paths,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return block
    if subcommand in one_path_commands:
        command = [local_command_path("rclone"), subcommand, str(source), *args]
    else:
        command = [local_command_path("rclone"), subcommand, source, destination, *args]
    return process_executor(
        command=command,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_artifacts,
        tool_id="rclone",
        env_id="remote-transfer",
        side_effect_level="P4_remote_file_write",
        qualification_boundary="rclone result only; not artifact promotion or final scientific success",
    )


def remote_checksum(arguments: JsonDict, *, process_executor, remote_executor) -> JsonDict:
    location = str(arguments["location"]).lower()
    requested_path = str(arguments["path"])
    algorithm = str(arguments.get("algorithm") or "sha256").lower()
    if algorithm not in {"sha256", "md5"}:
        raise ValueError(f"unsupported checksum algorithm: {algorithm}")
    if location == "local":
        return local_checksum(path=Path(requested_path), algorithm=algorithm)
    if location == "remote":
        target = normalize_remote_target(optional_string(arguments.get("target")))
        configured_root, root_error = remote_project_root_for_target(
            target, fallback_root=REMOTE_PROJECT_ROOT
        )
        checksum_root = optional_string(arguments.get("remote_root")) or configured_root
        if not checksum_root:
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker=root_error or "remote_root_not_configured",
                requested_remote_path=requested_path,
            )
        blocker = remote_read_path_blocker(requested_path, remote_root=checksum_root)
        if not blocker and is_remote_sensitive_content_name(requested_path):
            blocker = "remote_sensitive_content_forbidden"
        if blocker:
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker=blocker,
                requested_remote_path=requested_path,
            )
        timeout_seconds = int(arguments.get("timeout_seconds") or 120)
        resolve_result = resolve_remote_transfer_source(
            target,
            requested_path,
            timeout_seconds=timeout_seconds,
            remote_root=checksum_root,
            process_executor=process_executor,
            remote_executor=remote_executor,
        )
        if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_source_resolution_failed",
                requested_remote_path=requested_path,
                resolve_result=resolve_result,
            )
        path = str(resolve_result["path"])
        blocker = remote_read_path_blocker(path, remote_root=checksum_root)
        if not blocker and is_remote_sensitive_content_name(path):
            blocker = "remote_sensitive_content_forbidden"
        if blocker:
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker=blocker,
                requested_remote_path=requested_path,
                resolved_remote_path=path,
            )
        command = "sha256sum" if algorithm == "sha256" else "md5sum"
        result = remote_executor(
            target=target,
            remote_command=quote_linux_args([command, path]),
            timeout_seconds=timeout_seconds,
            expected_outputs=[],
            tool_id=command,
            side_effect_level="P3_remote_read",
        )
        return {
            **result,
            "requested_remote_path": requested_path,
            "resolved_remote_path": path,
            "remote_source_guard": "PASS",
        }
    raise ValueError("location must be local or remote")


def remote_pack(arguments: JsonDict, *, process_executor, remote_executor) -> JsonDict:
    paths = [str(path) for path in arguments["paths"]]
    if not paths:
        raise ValueError("paths must not be empty")
    target = normalize_remote_target(optional_string(arguments.get("target")))
    configured_root, root_error = remote_project_root_for_target(
        target,
        fallback_root=REMOTE_PROJECT_ROOT,
    )
    remote_root = optional_string(arguments.get("remote_root")) or configured_root
    if not remote_root:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=root_error or "remote_root_not_configured",
        )
    archive_path = str(arguments["archive_path"])
    workdir = optional_string(arguments.get("workdir"))
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    resources = dict(arguments.get("resources") or {})
    expected_artifacts = [str(path) for path in arguments.get("expected_outputs") or []]
    if not expected_artifacts:
        expected_artifacts = [posixpath.basename(archive_path)]

    def requested_absolute_path(path: str) -> str:
        if path.startswith("/"):
            return posixpath.normpath(path)
        if not workdir:
            raise ValueError("remote_pack relative paths require workdir")
        return posixpath.normpath(posixpath.join(workdir, path))

    requested_workdir = posixpath.normpath(workdir) if workdir else None
    requested_archive_path = requested_absolute_path(archive_path)
    requested_source_paths = [requested_absolute_path(path) for path in paths]
    sensitive_source = next(
        (path for path in requested_source_paths if is_remote_sensitive_content_name(path)),
        None,
    )
    if sensitive_source:
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="remote_sensitive_content_forbidden",
            requested_remote_path=sensitive_source,
        )
    requested_remote_paths = [
        path
        for path in [requested_workdir, requested_archive_path, *requested_source_paths]
        if path
    ]
    for remote_path in requested_remote_paths:
        if blocker := remote_read_path_blocker(remote_path, remote_root=remote_root):
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker=blocker,
                requested_remote_path=remote_path,
            )
    candidate = canonical_remote_mutation_command(
        "remote_pack",
        target=target,
        archive_path=archive_path,
        paths=paths,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_pack",
        command_candidate=candidate,
        target=target,
        remote_paths=requested_remote_paths,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return block
    resolved_workdir: str | None = None
    if requested_workdir:
        workdir_result = resolve_remote_transfer_source(
            target,
            requested_workdir,
            timeout_seconds=timeout_seconds,
            remote_root=remote_root,
            scan_descendants=False,
            process_executor=process_executor,
            remote_executor=remote_executor,
        )
        if workdir_result.get("status") != "completed" or not workdir_result.get("path"):
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_workdir_resolution_failed",
                requested_remote_path=requested_workdir,
                resolve_result=workdir_result,
            )
        resolved_workdir = str(workdir_result["path"])
    archive_result = resolve_remote_transfer_destination(
        target,
        requested_archive_path,
        timeout_seconds=timeout_seconds,
        remote_root=remote_root,
        process_executor=process_executor,
        remote_executor=remote_executor,
    )
    if archive_result.get("status") != "completed" or not archive_result.get("path"):
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker="remote_destination_resolution_failed",
            requested_remote_path=requested_archive_path,
            resolve_result=archive_result,
        )
    resolved_archive_path = str(archive_result["path"])
    resolved_source_paths: list[str] = []
    for requested_source_path in requested_source_paths:
        source_result = resolve_remote_transfer_source(
            target,
            requested_source_path,
            timeout_seconds=timeout_seconds,
            remote_root=remote_root,
            process_executor=process_executor,
            remote_executor=remote_executor,
        )
        if source_result.get("status") != "completed" or not source_result.get("path"):
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_source_resolution_failed",
                requested_remote_path=requested_source_path,
                resolve_result=source_result,
            )
        resolved_source_paths.append(str(source_result["path"]))
    resolved_remote_paths = [
        path for path in [resolved_workdir, resolved_archive_path, *resolved_source_paths] if path
    ]
    for remote_path in resolved_remote_paths:
        if blocker := remote_read_path_blocker(remote_path, remote_root=remote_root):
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker=blocker,
                requested_archive_path=requested_archive_path,
                resolved_archive_path=resolved_archive_path,
                resolved_remote_path=remote_path,
            )
    resolved_block, _resolved_authorization = admit_remote_mutation(
        arguments,
        action="remote_pack",
        command_candidate=candidate,
        target=target,
        remote_paths=resolved_remote_paths,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if resolved_block:
        return resolved_block
    lines = ["set -e"]
    command_paths = resolved_source_paths
    if resolved_workdir:
        if any(not remote_path_under(path, resolved_workdir) for path in resolved_source_paths):
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_pack_source_outside_workdir",
                resolved_workdir=resolved_workdir,
                resolved_source_paths=resolved_source_paths,
            )
        command_paths = [
            posixpath.relpath(path, resolved_workdir) for path in resolved_source_paths
        ]
        lines.append(f"cd {quote_linux(resolved_workdir)}")
    lines.append(quote_linux_args(["tar", "-czf", resolved_archive_path, *command_paths]))
    lines.append(quote_linux_args(["test", "-f", resolved_archive_path]))
    result = remote_executor(
        target=target,
        remote_command="bash -lc " + quote_linux("\n".join(lines)),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="tar",
        side_effect_level="P4_remote_file_write",
    )
    return {
        **result,
        "requested_archive_path": archive_path,
        "resolved_archive_path": resolved_archive_path,
        "resolved_source_paths": resolved_source_paths,
        "remote_destination_guard": "PASS",
        **({"authorization": _authorization} if _authorization else {}),
    }
