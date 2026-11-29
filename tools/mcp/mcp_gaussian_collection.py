"""Collect Gaussian logs and verify original file identity before parser handoff."""
from __future__ import annotations

import posixpath
import re
from pathlib import Path

from chem_mcp_shared import JsonDict, is_remote_sensitive_content_name
from mcp_collection_files import _project_collection_transfer_summary, _project_reuse_collected_file
from mcp_operation_values import file_sha256 as file_sha256
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import remote_path_under as remote_path_under
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload


def _project_facade_collect_gaussian_log(
    delegated: JsonDict,
    *,
    project_root: Path,
    local_dir: Path,
    log_name: str,
    remote_workdir: str,
) -> tuple[JsonDict, list[str]]:
    result = _project_facade_result_payload(delegated)
    blockers: list[str] = []
    result_blockers = result.get("blockers")
    if isinstance(result_blockers, list):
        blockers.extend(str(item) for item in result_blockers)
    if delegated.get("call_status") not in {None, "ok"}:
        blockers.append("gaussian_log_collection_failed")
    result_status = str(result.get("status") or delegated.get("result_status") or "").lower()
    if result_status in {"block", "blocked", "error", "failed"}:
        blockers.append("gaussian_log_collection_failed")
    artifacts = result.get("artifacts")
    if not isinstance(artifacts, list):
        manifest = result.get("artifact_manifest")
        artifacts = manifest.get("present") if isinstance(manifest, dict) else []
    collected: list[JsonDict] = []
    for item in artifacts if isinstance(artifacts, list) else []:
        if not isinstance(item, dict) or optional_string(item.get("name")) != log_name:
            continue
        raw_path = optional_string(item.get("local_path")) or optional_string(item.get("path"))
        if not raw_path:
            continue
        path = Path(raw_path).resolve(strict=False)
        if not path.is_relative_to(local_dir) or not path.is_relative_to(project_root):
            blockers.append("gaussian_log_outside_project")
            continue
        if not path.is_file():
            blockers.append("gaussian_log_missing_after_collection")
            continue
        local_sha256 = file_sha256(path)
        for field in ("sha256", "local_sha256"):
            declared = optional_string(item.get(field))
            if declared and declared.lower() != local_sha256.lower():
                blockers.append("gaussian_log_hash_mismatch")
        remote_sha256 = optional_string(item.get("remote_sha256"))
        if remote_sha256 and remote_sha256.lower() != local_sha256.lower():
            blockers.append("gaussian_log_hash_mismatch")
        collected.append(
            {
                "name": log_name,
                "local_path": str(path),
                "remote_path": posixpath.join(remote_workdir, log_name),
                "local_sha256": local_sha256,
                "remote_sha256": remote_sha256,
                "size": path.stat().st_size,
            }
        )
        break
    if not collected:
        blockers.append("gaussian_log_missing_after_collection")
    collection_status = "completed" if not blockers else "failed"
    return (
        {
            "collection_status": collection_status,
            "expected": [log_name],
            "missing": [] if collected else [log_name],
            "artifacts": collected,
            "local_dir": str(local_dir),
            "remote_workdir": remote_workdir,
            "hash_verification": "sha256",
        },
        sorted(set(blockers)),
    )


def _project_facade_collect_gaussian_read_only_log(*, arguments: JsonDict, project_root: Path, local_dir: Path, remote_workdir: str, log_name: str, checksum_tool, download, resolve_source) -> JsonDict:
    """Read one declared Gaussian log without creating a remote archive."""

    target = optional_string(arguments.get("target"))
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    resolved_workdir_result = resolve_source(
        target,
        remote_workdir,
        timeout_seconds=timeout_seconds,
        remote_root=optional_string(arguments.get("remote_root")),
        scan_descendants=False,
    )
    if resolved_workdir_result.get("status") != "completed" or not resolved_workdir_result.get(
        "path"
    ):
        return {
            "status": "blocked",
            "result": {
                "status": "blocked",
                "blockers": ["remote_workdir_resolution_failed"],
                "resolve_result": resolved_workdir_result,
            },
            "side_effects_executed": False,
            "mutating_side_effects_executed": False,
        }
    resolved_workdir = str(resolved_workdir_result["path"])
    local_dir.mkdir(parents=True, exist_ok=True)
    remote_path = posixpath.join(remote_workdir, log_name)
    resolved_result = resolve_source(
        target,
        remote_path,
        timeout_seconds=timeout_seconds,
        remote_root=optional_string(arguments.get("remote_root")),
        scan_descendants=False,
    )
    blockers: list[str] = []
    transfer_results: list[JsonDict] = []
    artifacts: list[JsonDict] = []
    resolved_remote_path = optional_string(resolved_result.get("path"))
    if resolved_result.get("status") != "completed" or not resolved_remote_path:
        blockers.append(f"remote_artifact_resolution_failed:{log_name}")
    elif not remote_path_under(resolved_remote_path, resolved_workdir):
        blockers.append(f"remote_artifact_outside_workdir:{log_name}")
    elif is_remote_sensitive_content_name(resolved_remote_path):
        blockers.append(f"remote_sensitive_content_forbidden:{log_name}")
    local_path = (local_dir / log_name).resolve(strict=False)
    if not local_path.is_relative_to(local_dir) or not local_path.is_relative_to(project_root):
        blockers.append(f"gaussian_local_artifact_outside_project:{log_name}")
    elif local_path.exists() or local_path.is_symlink():
        if not blockers:
            try:
                artifacts.append(_project_reuse_collected_file(arguments, local_path, resolved_remote_path, log_name, checksum_tool=checksum_tool))
            except (OSError, ValueError) as exc:
                blockers.append(str(exc))
    elif not blockers:
        transfer = download(
            {
                "target": target,
                "remote_root": optional_string(arguments.get("remote_root")),
                "remote_path": resolved_remote_path,
                "local_path": str(local_path),
                "allowed_local_root": str(local_dir),
                "method": "scp",
                "create_parents": True,
                "timeout_seconds": timeout_seconds,
                **(
                    {"max_bytes": arguments["_observation_max_bytes"]}
                    if "_observation_max_bytes" in arguments
                    else {}
                ),
                "expected_outputs": [str(local_path)],
            }
        )
        transfer_results.append(transfer)
        transfer_status = str(transfer.get("status") or "").lower()
        if transfer_status not in {"completed", "ok"} or not local_path.is_file():
            blockers.append(f"gaussian_artifact_transfer_failed:{log_name}")
        else:
            checksum = checksum_tool(
                {
                    "location": "remote",
                    "remote_root": optional_string(arguments.get("remote_root")),
                    "target": target,
                    "path": resolved_remote_path,
                    "algorithm": "sha256",
                    "timeout_seconds": timeout_seconds,
                }
            )
            checksum_parts = str(checksum.get("stdout") or "").strip().split()
            remote_sha256 = checksum_parts[0].lower() if checksum_parts else None
            local_sha256 = file_sha256(local_path)
            if (
                checksum.get("status") not in {"completed", "ok"}
                or remote_sha256 is None
                or re.fullmatch(r"[0-9a-f]{64}", remote_sha256) is None
            ):
                blockers.append(f"gaussian_artifact_hash_read_failed:{log_name}")
            elif remote_sha256 != local_sha256.lower():
                blockers.append(f"gaussian_artifact_hash_mismatch:{log_name}")
            else:
                artifacts.append(
                    {
                        "name": log_name,
                        "path": str(local_path),
                        "local_sha256": local_sha256,
                        "remote_sha256": remote_sha256,
                        "transfer_status": transfer_status,
                    }
                )
    status = "collected" if not blockers and len(artifacts) == 1 else "blocked"
    return {
        "status": "ok" if status == "collected" else "blocked",
        "result": {
            "status": status,
            "backend": str(arguments.get("backend") or "remote").lower(),
            "remote_workdir": resolved_workdir,
            "local_dir": str(local_dir),
            "artifacts": artifacts,
            "blockers": sorted(set(blockers)),
            "transfers": transfer_results,
            "collection_strategy": "per_file_remote_transfer",
            "remote_archive_strategy": None,
            "transfer_summary": _project_collection_transfer_summary(artifacts),
        },
        "side_effects_executed": bool(transfer_results),
        "mutating_side_effects_executed": False,
    }
