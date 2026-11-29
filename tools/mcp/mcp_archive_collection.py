"""Collect named historical artifacts with safe archive extraction and unchanged byte identities."""
from __future__ import annotations

import json
import posixpath
import shutil
import tarfile
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from chem_compute_core.file_output import publish_new_bytes
from chem_mcp_shared import JsonDict
from mcp_collection_files import _check_new_collection_manifest, _copy_local_collection_entries
from mcp_operation_values import file_sha256 as file_sha256
from mcp_operation_values import invalid_remote_artifact_pattern as invalid_remote_artifact_pattern
from mcp_operation_values import normalize_remote_target as normalize_remote_target
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import quote_linux as quote_linux
from mcp_remote_admission import admit_remote_mutation as admit_remote_mutation
from mcp_remote_admission import (
    canonical_remote_mutation_command as canonical_remote_mutation_command,
)
from mcp_transfer import _local_vasp_structure_path as _local_vasp_structure_path
from servers.authorization import assert_no_reparse_path


def gaussian_artifact_role(name: str) -> str:
    lower = name.lower()
    if lower.endswith(".log"):
        return "log"
    if lower.endswith(".out"):
        return "stdout"
    if lower.endswith(".err"):
        return "stderr"
    if lower.endswith(".chk"):
        return "checkpoint"
    if lower.endswith(".fchk"):
        return "formatted_checkpoint"
    if lower.endswith(".cube"):
        return "cube"
    if lower.endswith((".wfn", ".wfx")):
        return "wavefunction"
    if lower.startswith("fort."):
        return "fort"
    return "artifact"


def collect_named_or_glob_artifacts(arguments: JsonDict, *, default_artifacts: list[str], manifest_name: str, gaussian_boundary, pack_tool, download, resolve_source, remote_executor) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    source_dir = str(arguments["remote_workdir"])
    local_dir = Path(str(arguments["local_dir"])).resolve()
    artifact_names = [str(name) for name in arguments.get("artifact_names") or default_artifacts]
    recursive = bool(arguments.get("recursive"))
    if any(invalid_remote_artifact_pattern(name) for name in artifact_names):
        return gaussian_boundary(
            {"blockers": ["invalid_artifact_pattern"], "artifact_names": artifact_names},
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    if backend == "local":
        return _collect_local_named_artifacts(
            artifact_names=artifact_names,
            backend=backend,
            gaussian_boundary=gaussian_boundary,
            local_dir=local_dir,
            manifest_name=manifest_name,
            recursive=recursive,
            source_dir=source_dir,
        )
    return _collect_remote_named_artifacts(arguments=arguments, backend=backend, source_dir=source_dir, local_dir=local_dir, artifact_names=artifact_names, recursive=recursive, manifest_name=manifest_name, gaussian_boundary=gaussian_boundary, pack_tool=pack_tool, download=download, resolve_source=resolve_source, remote_executor=remote_executor)


def safe_extract_tar(
    archive: tarfile.TarFile,
    destination: Path,
    *,
    expected_paths: Iterable[str] | None = None,
    expected_files_only: bool = False,
    reserved_names: tuple[str, ...] = (),
    rename_vasp_structures: bool = False,
) -> None:
    """Check the entire namespace, then stream files into exclusive new names."""
    destination = destination.resolve()
    members: dict[PurePosixPath, tarfile.TarInfo] = {}
    directories: set[PurePosixPath] = set()

    def relative_path(name: str) -> PurePosixPath:
        path = PurePosixPath(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or "\\" in name
            or ":" in name
            or any(character in name for character in "\r\n\0")
        ):
            raise ValueError(f"unsafe tar member path: {name}")
        return path

    reserved = {relative_path(name) for name in reserved_names}
    for member in archive.getmembers():
        path = relative_path(member.name)
        tarfile.data_filter(member, str(destination))
        if not member.isfile() and not member.isdir():
            raise tarfile.FilterError(
                f"archive links and special files are forbidden: {member.name}"
            )
        if not path.parts:
            if member.isdir():
                continue
            raise ValueError("archive file name is empty")
        if path in members or path in reserved:
            raise ValueError(f"duplicate or reserved tar member path: {member.name}")
        members[path] = member
        directories.update(parent for parent in path.parents if parent.parts)
        if member.isdir():
            directories.add(path)
    if any(path in members and not members[path].isdir() for path in directories):
        raise ValueError("archive file conflicts with a directory path")
    if directories & reserved:
        raise ValueError("archive directory conflicts with a reserved output path")
    if expected_paths is not None:
        expected = {relative_path(name) for name in expected_paths}
        if not expected or any(not path.parts for path in expected):
            raise ValueError("archive requires nonempty expected output paths")
        namespace = set(members) | directories
        if not expected.issubset(namespace):
            raise ValueError("archive is missing listed output paths")
        if expected_files_only and any(
            path not in members or not members[path].isfile() for path in expected
        ):
            raise ValueError("archive listed outputs must be regular files")
        if any(
            not any(
                path.is_relative_to(root) or (path in directories and root.is_relative_to(path))
                for root in expected
            )
            for path in members
        ):
            raise ValueError("archive contains unlisted output paths")
    target_paths = {
        path: (
            _local_vasp_structure_path(destination.joinpath(*path.parts)).relative_to(destination)
            if rename_vasp_structures and member.isfile()
            else path
        )
        for path, member in members.items()
    }
    if len(set(target_paths.values())) != len(target_paths):
        raise ValueError("archive files map to the same local destination")
    target_directories = set(directories)
    target_directories.update(
        parent
        for target in target_paths.values()
        for parent in target.parents
        if parent.parts
    )
    file_targets = {
        target_paths[path] for path, member in members.items() if member.isfile()
    }
    if any(path in file_targets for path in target_directories):
        raise ValueError("archive file conflicts with a renamed directory path")
    # Reject every known conflict before the first directory or file is created.
    for path, member in members.items():
        target_path = target_paths[path]
        target = destination.joinpath(*target_path.parts)
        assert_no_reparse_path(destination, target)
        if target.exists() and (not member.isdir() or not target.is_dir()):
            raise FileExistsError(f"cannot replace existing archive destination: {target}")
    for path in target_directories:
        target = destination.joinpath(*path.parts)
        assert_no_reparse_path(destination, target)
        if target.exists() and not target.is_dir():
            raise FileExistsError(f"archive parent is not a directory: {target}")
    destination.mkdir(parents=True, exist_ok=True)
    for path in sorted(target_directories, key=lambda value: (len(value.parts), value.parts)):
        target = destination.joinpath(*path.parts)
        assert_no_reparse_path(destination, target)
        target.mkdir(exist_ok=True)
    for path, member in members.items():
        if member.isdir():
            continue
        target = destination.joinpath(*target_paths[path].parts)
        assert_no_reparse_path(destination, target)
        reader = archive.extractfile(member)
        if reader is None:
            raise ValueError(f"archive file data is missing: {member.name}")
        with reader, target.open("xb") as writer:
            shutil.copyfileobj(reader, writer, length=1024 * 1024)


def _collect_local_named_artifacts(*, artifact_names, backend, gaussian_boundary, local_dir, manifest_name, recursive, source_dir) -> JsonDict:
    """Copy selected local artifacts with the existing exclusive publication contract."""
    local_dir.mkdir(parents=True, exist_ok=True)
    source = Path(source_dir).resolve()
    artifacts = []
    blockers = []
    manifest_path = local_dir / manifest_name
    planned: dict[Path, tuple[Path, str, bool]] = {}
    try:
        _check_new_collection_manifest(manifest_path, ())
        if not source.exists() or not source.is_dir():
            blockers.append("source_dir_missing")
        else:
            for pattern in artifact_names:
                globber = source.rglob if recursive else source.glob
                matches = (
                    list(globber(pattern))
                    if any(ch in pattern for ch in "*?[]")
                    else [source / pattern]
                )
                for src in matches:
                    assert_no_reparse_path(source, src)
                    relative_source = src.relative_to(source).as_posix()
                    dst = local_dir / relative_source if recursive else local_dir / src.name
                    if dst in planned and planned[dst][0] != src:
                        raise ValueError("different collection sources map to one destination")
                    planned[dst] = (src, relative_source, src.is_file())
        _check_new_collection_manifest(manifest_path, planned)
        _copy_local_collection_entries(
            ((src, dst) for dst, (src, _, present) in planned.items() if present),
            source_root=source,
            destination_root=local_dir,
            reserved_paths=(manifest_path,),
        )
        for dst, (src, relative_source, present) in planned.items():
            exists = present and dst.is_file()
            artifacts.append(
                {
                    "name": src.name,
                    "role": gaussian_artifact_role(src.name),
                    "source": str(src),
                    "relative_source": relative_source,
                    "path": str(dst),
                    "exists": exists,
                    "sha256": file_sha256(dst) if exists else None,
                }
            )
    except (OSError, ValueError) as exc:
        return gaussian_boundary(
            {
                "backend": backend,
                "source_dir": str(source),
                "local_dir": str(local_dir),
                "recursive": recursive,
                "artifacts": [],
                "blockers": [
                    "local_destination_exists"
                    if isinstance(exc, FileExistsError)
                    else "local_collection_failed"
                ],
                "collection_error": type(exc).__name__,
            },
            status="BLOCK",
            side_effect_level="P2_local_file_write",
        )
    if not any(bool(artifact.get("exists")) for artifact in artifacts):
        blockers.append("missing_outputs")
    manifest = {
        "backend": backend,
        "source_dir": str(source),
        "local_dir": str(local_dir),
        "recursive": recursive,
        "artifacts": artifacts,
    }
    try:
        publish_new_bytes(manifest_path, json.dumps(manifest, indent=2).encode("utf-8"))
    except OSError as exc:
        return gaussian_boundary(
            {
                **manifest,
                "artifacts": [],
                "blockers": [
                    "local_destination_exists"
                    if isinstance(exc, FileExistsError)
                    else "collection_manifest_publish_failed"
                ],
                "publication_error": type(exc).__name__,
            },
            status="BLOCK",
            side_effect_level="P2_local_file_write",
        )
    return gaussian_boundary(
        {
            **manifest,
            "blockers": blockers,
            "manifest_path": str(manifest_path),
            "output_refs": [str(manifest_path)],
        },
        status="BLOCK" if blockers else "ok",
        side_effect_level="P2_local_file_write",
    )


def _collect_remote_named_artifacts(*, arguments, backend, source_dir, local_dir, artifact_names, recursive, manifest_name, gaussian_boundary, pack_tool, download, resolve_source, remote_executor):
    """Resolve the authorized remote source and list its requested artifacts."""
    target = normalize_remote_target(optional_string(arguments.get("target")))
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    resources = dict(arguments.get("resources") or {})
    candidate = canonical_remote_mutation_command(
        "remote_collect_gaussian_outputs",
        backend=backend,
        target=target,
        remote_workdir=source_dir,
        local_dir=str(local_dir),
        artifact_names=artifact_names,
        recursive=recursive,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=artifact_names,
    )
    block, authorization = admit_remote_mutation(
        arguments,
        action="remote_collect_gaussian_outputs",
        command_candidate=candidate,
        target=target,
        remote_paths=[source_dir],
        timeout_seconds=timeout_seconds,
        expected_artifacts=artifact_names,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return gaussian_boundary(
            {
                "blockers": list(block.get("blockers") or []),
                "authorization": block.get("authorization"),
                "command_candidate": candidate,
            },
            status="BLOCK",
            side_effect_level="P4_remote_file_write",
        )
    resolve_result = resolve_source(
        target,
        source_dir,
        timeout_seconds=timeout_seconds,
    )
    if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
        return gaussian_boundary(
            {
                "blockers": ["remote_source_dir_resolution_failed"],
                "source_dir": source_dir,
                "resolve_result": resolve_result,
            },
            status="BLOCK",
            side_effect_level="P3_remote_read",
        )
    requested_source_dir = source_dir
    source_dir = str(resolve_result["path"])
    resolved_block, authorization = admit_remote_mutation(
        arguments,
        action="remote_collect_gaussian_outputs",
        command_candidate=candidate,
        target=target,
        remote_paths=[source_dir],
        timeout_seconds=timeout_seconds,
        expected_artifacts=artifact_names,
        side_effect_level="P4_remote_file_write",
    )
    if resolved_block:
        return gaussian_boundary(
            {
                "blockers": list(resolved_block.get("blockers") or []),
                "authorization": resolved_block.get("authorization"),
                "requested_source_dir": requested_source_dir,
                "source_dir": source_dir,
            },
            status="BLOCK",
            side_effect_level="P4_remote_file_write",
        )
    local_dir.mkdir(parents=True, exist_ok=True)
    list_script = "\n".join(
        [
            "set -e",
            f"cd {quote_linux(source_dir)}",
            "shopt -s nullglob",
            (
                "find . -type f \\( "
                + " -o ".join(f"-name {quote_linux(name)}" for name in artifact_names)
                + " \\) -printf '%P\\n'"
                if recursive
                else "patterns=("
                + " ".join(quote_linux(name) for name in artifact_names)
                + '); for pattern in "${patterns[@]}"; do for p in $pattern; do [ -f "$p" ] && printf \'%s\\n\' "$p"; done; done'
            ),
        ]
    )
    list_result = remote_executor(
        target=target,
        remote_command="bash -lc " + quote_linux(list_script),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="remote-list-gaussian-artifacts",
        side_effect_level="P3_remote_read",
    )
    existing = [
        line.strip() for line in str(list_result.get("stdout") or "").splitlines() if line.strip()
    ]
    if not existing:
        return gaussian_boundary(
            {"blockers": ["missing_outputs"], "list_result": list_result, "artifacts": []},
            status="BLOCK",
            side_effect_level="P3_remote_read",
        )
    return _download_named_artifact_archive(arguments=arguments, backend=backend, source_dir=source_dir, requested_source_dir=requested_source_dir, local_dir=local_dir, artifact_names=artifact_names, recursive=recursive, manifest_name=manifest_name, target=target, timeout_seconds=timeout_seconds, resources=resources, authorization=authorization, existing=existing, list_result=list_result, gaussian_boundary=gaussian_boundary, pack_tool=pack_tool, download=download)


def _download_named_artifact_archive(*, arguments, backend, source_dir, requested_source_dir, local_dir, artifact_names, recursive, manifest_name, target, timeout_seconds, resources, authorization, existing, list_result, gaussian_boundary, pack_tool, download):
    """Download a listed archive and publish only validated members and their manifest."""
    archive = local_dir / "remote_gaussian_artifacts.tgz"
    remote_archive = f"{source_dir.rstrip('/')}/chem_compute_gaussian_artifacts.tgz"
    pack_result = pack_tool(
        {
            "target": target,
            "archive_path": remote_archive,
            "paths": existing,
            "workdir": source_dir,
            "timeout_seconds": timeout_seconds,
            "expected_outputs": [posixpath.basename(remote_archive)],
            "resources": resources,
            "authorization_ticket": arguments.get("authorization_ticket"),
            "authorization_ticket_path": arguments.get("authorization_ticket_path"),
            "project_lease_path": arguments.get("project_lease_path"),
            "lease_id": arguments.get("lease_id"),
            "project_operation": arguments.get("project_operation"),
            "project_engine": "gaussian",
            "project_root": arguments.get("project_root"),
        }
    )
    if pack_result.get("status") not in {"completed", "ok"}:
        return gaussian_boundary(
            {
                "blockers": list(pack_result.get("blockers") or ["remote_pack_failed"]),
                "list_result": list_result,
                "pack_result": pack_result,
                "artifacts": [],
                "authorization": authorization,
            },
            status="BLOCK",
            side_effect_level="P4_remote_file_write",
        )
    get_result = download(
        {
            "target": target,
            "remote_path": remote_archive,
            "local_path": str(archive),
            "allowed_local_root": str(local_dir),
            "method": "scp",
            "timeout_seconds": timeout_seconds,
        }
    )
    if get_result.get("status") != "completed" or not archive.is_file():
        return gaussian_boundary(
            {
                "backend": backend,
                "source_dir": source_dir,
                "requested_source_dir": requested_source_dir,
                "local_dir": str(local_dir),
                "recursive": recursive,
                "blockers": (
                    list(get_result.get("blockers") or ["remote_archive_download_failed"])
                    if get_result.get("status") != "completed"
                    else ["downloaded_archive_missing"]
                ),
                "artifacts": [],
                "list_result": list_result,
                "pack_result": pack_result,
                "get_result": get_result,
                "authorization": authorization,
                "remote_archive_path": remote_archive,
                "archive_path": str(archive),
            },
            status="BLOCK",
            side_effect_level="P3_remote_read",
        )
    artifacts = []
    manifest_path = local_dir / manifest_name
    try:
        if manifest_path.exists() or manifest_path.is_symlink():
            raise FileExistsError(f"cannot replace existing collection manifest: {manifest_path}")
        with tarfile.open(archive, "r:gz") as handle:
            safe_extract_tar(
                handle,
                local_dir,
                expected_paths=existing,
                expected_files_only=True,
                reserved_names=(archive.name, manifest_name),
            )
        for name in existing:
            path = local_dir / name
            artifacts.append(
                {
                    "name": Path(name).name,
                    "role": gaussian_artifact_role(Path(name).name),
                    "relative_source": str(Path(name).as_posix()),
                    "path": str(path),
                    "exists": path.exists(),
                    "sha256": file_sha256(path) if path.exists() and path.is_file() else None,
                }
            )
    except (OSError, ValueError, EOFError, tarfile.TarError) as exc:
        return gaussian_boundary(
            {
                "backend": backend,
                "source_dir": source_dir,
                "requested_source_dir": requested_source_dir,
                "local_dir": str(local_dir),
                "recursive": recursive,
                "blockers": [
                    "local_destination_exists"
                    if isinstance(exc, FileExistsError)
                    else "archive_extraction_failed"
                ],
                "extraction_error": type(exc).__name__,
                "artifacts": [],
                "list_result": list_result,
                "pack_result": pack_result,
                "get_result": get_result,
                "authorization": authorization,
                "remote_archive_path": remote_archive,
                "archive_path": str(archive),
            },
            status="BLOCK",
            side_effect_level="P3_remote_read",
        )
    manifest = {
        "backend": backend,
        "source_dir": source_dir,
        "requested_source_dir": requested_source_dir,
        "local_dir": str(local_dir),
        "recursive": recursive,
        "artifacts": artifacts,
        "list_result": list_result,
        "pack_result": pack_result,
        "get_result": get_result,
        "authorization": authorization,
    }
    try:
        publish_new_bytes(manifest_path, json.dumps(manifest, indent=2).encode("utf-8"))
    except OSError as exc:
        return gaussian_boundary(
            {
                **manifest,
                "artifacts": [],
                "blockers": [
                    "local_destination_exists"
                    if isinstance(exc, FileExistsError)
                    else "collection_manifest_publish_failed"
                ],
                "publication_error": type(exc).__name__,
            },
            status="BLOCK",
            side_effect_level="P3_remote_read",
        )
    return gaussian_boundary(
        {**manifest, "manifest_path": str(manifest_path), "output_refs": [str(manifest_path)]},
        status="ok" if get_result.get("status") == "completed" else "BLOCK",
        side_effect_level="P3_remote_read",
    )
