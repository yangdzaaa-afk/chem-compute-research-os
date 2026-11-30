"""Artifact selection, collection receipts and collection accounting."""
from __future__ import annotations

import json
import os
import posixpath
import uuid
from pathlib import Path

from chem_compute_core.file_output import publish_new_bytes
from chem_mcp_shared import JsonDict
from mcp_archive_collection import (
    collect_named_or_glob_artifacts as implementation_collect_named_or_glob_artifacts,
)
from mcp_collection_files import _check_new_collection_manifest as _check_new_collection_manifest
from mcp_execution_ports import run_remote_process
from mcp_gaussian_contracts import gaussian_remote_boundary as gaussian_remote_boundary
from mcp_operation_values import file_sha256 as file_sha256
from mcp_operation_values import normalize_remote_target as normalize_remote_target
from mcp_operation_values import optional_string as optional_string
from mcp_remote_admission import admit_remote_mutation as admit_remote_mutation
from mcp_remote_admission import (
    canonical_remote_mutation_command as canonical_remote_mutation_command,
)
from mcp_transfer_ports import (
    remote_checksum,
    remote_pack,
    remote_transfer_get,
    resolve_remote_transfer_source,
)
from mcp_vasp_archive_collection import (
    VASP_COLLECT_DEFAULT_ARTIFACTS,
    _collect_vasp_artifacts_after_authorization,
    remote_collect_vasp_artifacts,
)
from servers.authorization import record_project_execution, validate_project_lease_scope

GAUSSIAN_COLLECT_DEFAULT_ARTIFACTS = [
    "*.log",
    "*.out",
    "*.err",
    "*.chk",
    "*.fchk",
    "*.cube",
    "*.wfn",
    "*.wfx",
    "fort.*",
]


def transfer_collect_task_artifacts_with_hash(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    source_dir = str(arguments["source_dir"])
    local_dir = Path(str(arguments["local_dir"])).resolve()
    requested_manifest_path = Path(
        os.path.abspath(str(arguments.get("manifest_path") or local_dir / "artifact_manifest.json"))
    )
    manifest_path = requested_manifest_path.resolve()
    artifact_names = [str(name) for name in arguments.get("artifact_names") or []]
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    resources = dict(arguments.get("resources") or {})
    target = normalize_remote_target(optional_string(arguments.get("target")))
    if backend != "local":
        candidate = canonical_remote_mutation_command(
            "transfer_collect_task_artifacts_with_hash",
            backend=backend,
            target=target,
            source_dir=source_dir,
            local_dir=str(local_dir),
            artifact_names=artifact_names,
            manifest_path=str(manifest_path),
            timeout_seconds=timeout_seconds,
            resources=resources,
            expected_artifacts=artifact_names,
        )
        block, authorization = admit_remote_mutation(
            arguments,
            action="transfer_collect_task_artifacts_with_hash",
            command_candidate=candidate,
            target=target,
            remote_paths=[source_dir],
            timeout_seconds=timeout_seconds,
            expected_artifacts=artifact_names,
            side_effect_level="P4_remote_file_write",
        )
        if block:
            return block
    else:
        authorization = {"status": "not_applicable", "mode": "local"}
    try:
        effective_artifact_paths = (
            local_dir / posixpath.normpath(name.replace("\\", "/"))
            for name in artifact_names or VASP_COLLECT_DEFAULT_ARTIFACTS
        )
        _check_new_collection_manifest(requested_manifest_path, effective_artifact_paths)
    except (OSError, ValueError) as exc:
        return {
            "status": "BLOCK",
            "blockers": [
                "local_destination_exists"
                if isinstance(exc, FileExistsError)
                else "collection_manifest_conflict"
            ],
            "publication_error": type(exc).__name__,
            "authorization": authorization,
            "artifacts": [],
            "can_promote_to_success": False,
        }
    collect_arguments = {
        "backend": backend,
        "target": target,
        "remote_workdir": source_dir,
        "local_dir": str(local_dir),
        "artifact_names": artifact_names,
        "timeout_seconds": timeout_seconds,
        "resources": resources,
        "authorization_ticket": arguments.get("authorization_ticket"),
        "authorization_ticket_path": arguments.get("authorization_ticket_path"),
    }
    collected = (
        _collect_vasp_artifacts_after_authorization(
            collect_arguments,
            authorization=authorization,
        )
        if backend != "local"
        else remote_collect_vasp_artifacts(collect_arguments)
    )
    if collected.get("status") not in {"ok", "completed"}:
        return {
            "status": "BLOCK",
            "blockers": list(collected.get("blockers") or ["artifact_collection_failed"]),
            "collect_result": collected,
            "authorization": authorization,
            "can_promote_to_success": False,
        }
    collected_by_name = {
        str(item.get("name")): item
        for item in collected.get("artifacts", [])
        if isinstance(item, dict)
    }
    missing_names = [name for name in artifact_names if name not in collected_by_name]
    if missing_names:
        return {
            "status": "BLOCK",
            "blockers": [f"artifact_missing:{name}" for name in missing_names],
            "collect_result": collected,
            "authorization": authorization,
            "can_promote_to_success": False,
        }
    artifacts = []
    remote_hashes: dict[str, str] = {}
    hash_blockers: list[str] = []
    local_missing_names: list[str] = []
    remote_source_dir = str(collected.get("remote_workdir") or source_dir)
    for item in collected.get("artifacts", []):
        path = Path(str(item["path"]))
        if item.get("exists") is not False and path.exists() and path.is_file():
            local_sha256 = file_sha256(path)
            remote_sha256 = None
            if backend != "local":
                remote_path = posixpath.join(remote_source_dir, str(item["name"]))
                checksum = remote_checksum(
                    {
                        "location": "remote",
                        "target": target,
                        "path": remote_path,
                        "algorithm": "sha256",
                        "timeout_seconds": timeout_seconds,
                    }
                )
                raw_checksum = str(checksum.get("stdout") or "").strip().split()
                remote_sha256 = raw_checksum[0].lower() if raw_checksum else None
                if checksum.get("status") not in {"completed", "ok"} or remote_sha256 is None:
                    hash_blockers.append(f"remote_hash_read_failed:{item['name']}")
                elif remote_sha256 != local_sha256:
                    hash_blockers.append(f"remote_hash_mismatch:{item['name']}")
                if remote_sha256 is not None:
                    remote_hashes[str(item["name"])] = remote_sha256
            artifacts.append(
                {
                    "name": item["name"],
                    "path": str(path),
                    "size": path.stat().st_size,
                    "sha256": local_sha256,
                    "remote_sha256": remote_sha256,
                    "remote_hash_match": (
                        remote_sha256 == local_sha256 if remote_sha256 is not None else None
                    ),
                }
            )
        else:
            local_missing_names.append(str(item["name"]))
    hash_blockers.extend(f"local_artifact_missing:{name}" for name in local_missing_names)
    if hash_blockers:
        return {
            "status": "BLOCK",
            "blockers": list(dict.fromkeys(hash_blockers)),
            "artifacts": artifacts,
            "collect_result": collected,
            "authorization": authorization,
            "remote_hashes": remote_hashes,
            "can_promote_to_success": False,
        }
    manifest = {
        "backend": backend,
        "source_dir": source_dir,
        "local_dir": str(local_dir),
        "artifacts": artifacts,
        "remote_hashes": remote_hashes,
    }
    try:
        _check_new_collection_manifest(
            requested_manifest_path, (Path(str(item["path"])) for item in artifacts)
        )
        publish_new_bytes(manifest_path, json.dumps(manifest, indent=2).encode("utf-8"))
    except (OSError, ValueError) as exc:
        return {
            "status": "BLOCK",
            "blockers": [
                "local_destination_exists"
                if isinstance(exc, FileExistsError)
                else "collection_manifest_publish_failed"
            ],
            "publication_error": type(exc).__name__,
            "artifacts": [],
            "collect_result": collected,
            "authorization": authorization,
            "can_promote_to_success": False,
        }
    return {
        "status": "ok",
        "manifest_path": str(manifest_path),
        "artifacts": artifacts,
        "collect_result": collected,
        "authorization": authorization,
        "can_promote_to_success": False,
    }


def remote_collect_gaussian_outputs(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    lease_path = optional_string(arguments.get("project_lease_path"))
    operation = optional_string(arguments.get("project_operation"))
    if backend == "local" or not lease_path or not operation or arguments.get("dry_run") is True:
        return collect_named_or_glob_artifacts(
            arguments,
            default_artifacts=GAUSSIAN_COLLECT_DEFAULT_ARTIFACTS,
            manifest_name="gaussian_collect_manifest.json",
        )
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    authorization = validate_project_lease_scope(
        arguments,
        target=optional_string(arguments.get("target")),
        engine="gaussian",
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
            "blockers": authorization.get("blockers") or ["project_lease_required"],
            "authorization": authorization,
            "side_effect_level": "P4_remote_file_write",
            "can_promote_to_success": False,
        }
    record_arguments = {
        "project_lease_path": authorization["lease_path"],
        "lease_id": authorization["lease_id"],
        "project_root": arguments.get("project_root"),
        "run_id": str(arguments.get("run_id") or f"gaussian.collect.{uuid.uuid4().hex}"),
        "operation": operation,
        "action": "remote_collect_gaussian_outputs",
        "engine": "gaussian",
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
        result = collect_named_or_glob_artifacts(
        arguments,
        default_artifacts=GAUSSIAN_COLLECT_DEFAULT_ARTIFACTS,
        manifest_name="gaussian_collect_manifest.json",
        )
    except Exception as exc:
        result = {
            "status": "BLOCK",
            "blockers": ["remote_collection_failed"],
            "collection_error": type(exc).__name__,
        }
    execution_status = str(result.get("status") or "failed")
    result["execution_record"] = record_project_execution(
        {
            **record_arguments,
            "event": "completed" if execution_status in {"ok", "completed"} else "failed",
            "status": execution_status,
            "result_summary": execution_status,
        }
    )
    if result["execution_record"].get("status") != "ok":
        result["recording_error"] = "project_execution_record_not_saved"
        result["retry_permitted"] = False
    return result


def collect_named_or_glob_artifacts(
    arguments: JsonDict, *, default_artifacts: list[str], manifest_name: str
) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_collect_named_or_glob_artifacts(arguments, default_artifacts=default_artifacts, manifest_name=manifest_name, gaussian_boundary=gaussian_remote_boundary, pack_tool=remote_pack, download=remote_transfer_get, resolve_source=resolve_remote_transfer_source, remote_executor=run_remote_process)
