"""Collect GROMACS run and analysis artifacts while preserving their measured source identities."""
from __future__ import annotations

import posixpath
import re
from pathlib import Path, PurePosixPath

from chem_mcp_shared import JsonDict
from mcp_collection_files import _project_collection_transfer_summary, _project_reuse_collected_file
from mcp_operation_values import file_sha256 as file_sha256
from mcp_operation_values import invalid_remote_artifact_pattern as invalid_remote_artifact_pattern
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import remote_path_under as remote_path_under


def _project_facade_collect_gromacs_artifacts(delegated: JsonDict, *, arguments: JsonDict, project_root: Path, local_dir: Path, remote_workdir: str, checksum_tool, download) -> tuple[JsonDict, JsonDict, JsonDict]:
    """Transfer the engine-declared GROMACS outputs through the shared boundary."""

    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    manifest = result.get("artifact_manifest") if isinstance(result, dict) else {}
    present = manifest.get("present") if isinstance(manifest, dict) else []
    expected = [str(item) for item in arguments.get("artifact_names") or []]
    if not expected:
        expected = [
            str(item)
            for item in (manifest.get("expected") if isinstance(manifest, dict) else []) or []
        ]
    if not expected:
        expected = [
            str(item.get("name"))
            for item in present
            if isinstance(item, dict) and optional_string(item.get("name"))
        ]
    expected_set = set(expected)
    blockers = [
        str(item) for item in (result.get("blockers") if isinstance(result, dict) else []) or []
    ]
    collected: list[JsonDict] = []
    transfer_results: list[JsonDict] = []

    if not isinstance(present, list):
        present = []
        blockers.append("gromacs_artifact_manifest_invalid")
    if present:
        local_dir.mkdir(parents=True, exist_ok=True)
    for item in present:
        if not isinstance(item, dict):
            blockers.append("gromacs_artifact_manifest_invalid")
            continue
        name = optional_string(item.get("name"))
        remote_path = optional_string(item.get("remote_path"))
        remote_sha256 = optional_string(item.get("remote_sha256"))
        if (
            not name
            or invalid_remote_artifact_pattern(name)
            or PurePosixPath(name).name != name
            or name not in expected_set
        ):
            blockers.append("gromacs_artifact_not_declared")
            continue
        if not remote_path:
            remote_path = posixpath.join(remote_workdir, name)
        if not remote_path_under(remote_path, remote_workdir):
            blockers.append("gromacs_remote_artifact_outside_workdir")
            continue
        if not remote_sha256 or re.fullmatch(r"[0-9a-fA-F]{64}", remote_sha256) is None:
            blockers.append("gromacs_remote_hash_invalid")
            continue
        local_path = (local_dir / name).resolve(strict=False)
        if not local_path.is_relative_to(local_dir) or not local_path.is_relative_to(project_root):
            blockers.append("gromacs_local_artifact_outside_project")
            continue
        if local_path.exists() or local_path.is_symlink():
            try:
                collected.append(_project_reuse_collected_file(arguments, local_path, remote_path, name, checksum_tool=checksum_tool))
            except (OSError, ValueError) as exc:
                blockers.append(str(exc))
            continue
        transfer = download(
            {
                "target": arguments.get("target"),
                "remote_path": remote_path,
                "local_path": str(local_path),
                "allowed_local_root": str(local_dir),
                "method": "scp",
                "create_parents": True,
                "timeout_seconds": arguments.get("timeout_seconds") or 600,
                "expected_outputs": [str(local_path)],
                "remote_root": optional_string(arguments.get("remote_root")),
            }
        )
        transfer_results.append(transfer)
        transfer_status = str(transfer.get("status") or "").lower()
        if transfer_status not in {"completed", "ok"} or not local_path.is_file():
            blockers.append("gromacs_artifact_transfer_failed")
            continue
        local_sha256 = file_sha256(local_path)
        if local_sha256.lower() != remote_sha256.lower():
            blockers.append("gromacs_artifact_hash_mismatch")
        collected.append(
            {
                "name": name,
                "remote_path": remote_path,
                "local_path": str(local_path),
                "remote_sha256": remote_sha256.lower(),
                "local_sha256": local_sha256,
                "size": local_path.stat().st_size,
                "transfer_status": transfer_status,
            }
        )

    missing = [
        str(item) for item in (manifest.get("missing") if isinstance(manifest, dict) else []) or []
    ]
    collected_names = {str(item.get("name")) for item in collected}
    missing_expected = sorted(expected_set - collected_names)
    for name in missing_expected:
        if name not in missing:
            missing.append(name)
    if missing_expected:
        blockers.append("gromacs_expected_artifact_missing")
    collection_status = (
        "completed"
        if not blockers and len(collected) == len(expected_set)
        else "partial"
        if collected
        else "failed"
    )
    collection = {
        "collection_status": collection_status,
        "expected": expected,
        "missing": missing,
        "artifacts": collected,
        "transfers": transfer_results,
        "local_dir": str(local_dir),
        "remote_workdir": remote_workdir,
        "hash_verification": "sha256",
        "transfer_summary": _project_collection_transfer_summary(collected),
    }
    analysis_handoff = _project_facade_gromacs_analysis_handoff(
        collected,
        collection_status=collection_status,
        scientific_warnings=list(result.get("scientific_warnings") or [])
        if isinstance(result, dict)
        else [],
    )
    updated_result = {
        **result,
        "status": "BLOCK" if blockers else result.get("status", "ok"),
        "blockers": sorted(set(blockers)),
        "gromacs_collection": collection,
        "analysis_handoff": analysis_handoff,
        "side_effects_executed": bool(collected or transfer_results),
    }
    updated_delegated = {
        **delegated,
        "status": "blocked" if blockers else delegated.get("status", "ok"),
        "result_status": "blocked" if blockers else delegated.get("result_status", "ok"),
        "result": updated_result,
        "side_effects_executed": bool(collected or transfer_results),
        "mutating_side_effects_executed": False,
    }
    return updated_delegated, collection, analysis_handoff


def _project_facade_gromacs_analysis_handoff(
    artifacts: list[JsonDict],
    *,
    collection_status: str,
    scientific_warnings: list[str],
) -> JsonDict:
    trajectory_paths: list[str] = []
    energy_paths: list[str] = []
    log_paths: list[str] = []
    structure_paths: list[str] = []
    for artifact in artifacts:
        name = str(artifact.get("name") or "").lower()
        path = str(artifact.get("local_path") or "")
        if name.endswith((".xtc", ".trr", ".dcd")):
            trajectory_paths.append(path)
        elif name.endswith(".edr"):
            energy_paths.append(path)
        elif name.endswith((".log", ".out", ".err")):
            log_paths.append(path)
        elif name.endswith((".gro", ".pdb")):
            structure_paths.append(path)
    return {
        "status": "ready" if trajectory_paths or energy_paths else "not_ready",
        "collection_status": collection_status,
        "trajectory_paths": trajectory_paths,
        "energy_paths": energy_paths,
        "log_paths": log_paths,
        "structure_paths": structure_paths,
        "next_steps": [
            "index_collected_trajectory",
            "summarize_collected_energy",
            "review_sampling_and_convergence",
        ],
        "analysis_tools": [
            "md_analysis_energy_table",
            "md_analysis_diffusion_from_msd",
        ],
        "scientific_warnings": sorted(set(scientific_warnings)),
        "qualification_ceiling": "engineering_validation",
        "scientific_claims_released": False,
    }
