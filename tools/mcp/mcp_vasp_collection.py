"""Collect VASP artifacts through existing transfer ports and verify original byte identities."""
from __future__ import annotations

import posixpath
import re
from pathlib import Path

from chem_compute_core.collection_source_attestation import RemoteCollectionObservationV1
from chem_mcp_shared import JsonDict, is_remote_sensitive_content_name, remote_read_path_blocker
from mcp_collection_files import (
    _project_collection_transfer_summary,
    _project_facade_readback_file_facts,
    _project_reuse_collected_file,
)
from mcp_operation_values import file_sha256 as file_sha256
from mcp_operation_values import invalid_remote_artifact_pattern as invalid_remote_artifact_pattern
from mcp_operation_values import normalize_remote_target as normalize_remote_target
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import remote_path_under as remote_path_under
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload
from pydantic import ValidationError


def _project_facade_preflight_vasp_submission_collection(
    submission_output: object,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    requested_target: str | None,
    requested_remote_workdir: str | None,
    project_task_record: JsonDict | None,
) -> tuple[str, str]:
    """Bind a facade-selected original collection to the signed submission source."""

    from servers.vasp_submission_outputs import SubmissionOutputsRequest
    from vasp_submission_factory import build_vasp_submission_output_source

    request = SubmissionOutputsRequest.model_validate(submission_output)
    if request.operation != "collect" or request.parse_source != "remote":
        raise ValueError("project collection requires the original remote collect operation")
    source = build_vasp_submission_output_source(request.submission)
    source_project = source.project_root
    if source_project is None or source_project.resolve(strict=True) != project_root.resolve(
        strict=True
    ):
        raise ValueError("original VASP submission belongs to a different project")
    source_workdir = Path(request.submission.submission_locator).resolve(strict=True)
    if source_workdir != workdir.resolve(strict=True):
        raise ValueError("original VASP submission belongs to a different project task directory")
    native = source.submission.runner_result
    if native is None or native.run_handle is None:
        raise ValueError("original VASP submission run identity is unavailable")
    handle = native.run_handle
    if (
        not handle.task_id
        or source.submission.saga.task_key != handle.task_id
        or handle.remote_execution_binding is None
        or not handle.external_id
    ):
        raise ValueError("original VASP submission run identity is inconsistent")
    binding = handle.remote_execution_binding
    target = normalize_remote_target(binding.transport_target)
    remote_workdir = binding.remote_workdir
    if requested_target is not None and normalize_remote_target(requested_target) != target:
        raise ValueError("requested target does not match the original VASP submission")
    if requested_remote_workdir is not None and requested_remote_workdir != remote_workdir:
        raise ValueError("requested remote workdir does not match the original VASP submission")
    if not isinstance(project_task_record, dict):
        raise ValueError("current project task record is unavailable")
    if project_task_record.get("submission_uncertain") is True:
        raise ValueError("current project submission result is uncertain")
    task_context = project_task_record.get("context")
    task_workdir = task_context.get("workdir") if isinstance(task_context, dict) else None
    task_target = task_context.get("target") if isinstance(task_context, dict) else None
    task_remote_workdir = (
        task_context.get("remote_workdir") if isinstance(task_context, dict) else None
    )
    task_job_ids = project_task_record.get("job_ids")
    if not isinstance(task_context, dict):
        raise ValueError("current project task context is unavailable")
    if (
        project_task_record.get("project_root") != str(project_root.resolve(strict=True))
        or project_task_record.get("task_id") != task_id
        or task_context.get("engine") != "vasp"
    ):
        raise ValueError("current project task identity does not match the original submission")
    if (
        not isinstance(task_workdir, str)
        or not isinstance(task_target, str)
        or Path(task_workdir).resolve(strict=True) != source_workdir
        or normalize_remote_target(task_target) != target
        or task_remote_workdir != remote_workdir
        or not isinstance(task_job_ids, list)
        or handle.external_id not in task_job_ids
    ):
        raise ValueError("current project task record does not bind the original VASP run")
    return target, remote_workdir


def _project_facade_collect_vasp_outputs(
    delegated: JsonDict,
    *,
    project_root: Path,
    local_dir: Path,
    remote_workdir: str,
    expected_artifacts: list[str],
    target: str | None = None,
    create_observation: bool = False,
) -> tuple[JsonDict, list[str]]:
    result = _project_facade_result_payload(delegated)
    blockers: list[str] = []
    delegated_blockers = delegated.get("blockers")
    if isinstance(delegated_blockers, list):
        blockers.extend(str(item) for item in delegated_blockers)
    result_blockers = result.get("blockers")
    if isinstance(result_blockers, list):
        blockers.extend(str(item) for item in result_blockers)
    if delegated.get("call_status") not in {None, "ok"}:
        blockers.append("vasp_output_collection_failed")
    result_status = str(result.get("status") or delegated.get("result_status") or "").lower()
    if result_status in {"block", "blocked", "error", "failed"}:
        blockers.append("vasp_output_collection_failed")
    artifacts = result.get("artifacts")
    if not isinstance(artifacts, list):
        manifest = result.get("artifact_manifest")
        artifacts = manifest.get("present") if isinstance(manifest, dict) else []
    collected: list[JsonDict] = []
    expected = set(expected_artifacts)
    for item in artifacts if isinstance(artifacts, list) else []:
        if not isinstance(item, dict):
            blockers.append("vasp_artifact_manifest_invalid")
            continue
        name = optional_string(item.get("name"))
        if not name or name not in expected or invalid_remote_artifact_pattern(name):
            blockers.append("vasp_artifact_not_declared")
            continue
        raw_path = optional_string(item.get("local_path")) or optional_string(item.get("path"))
        if not raw_path:
            continue
        path = Path(raw_path).resolve(strict=False)
        if not path.is_relative_to(local_dir) or not path.is_relative_to(project_root):
            blockers.append("vasp_artifact_outside_project")
            continue
        if not path.exists():
            continue
        try:
            byte_size, local_sha256 = _project_facade_readback_file_facts(path)
        except (OSError, ValueError):
            blockers.append("vasp_artifact_readback_failed")
            continue
        for field in ("sha256", "local_sha256"):
            declared = optional_string(item.get(field))
            if declared and declared.lower() != local_sha256.lower():
                blockers.append("vasp_artifact_hash_mismatch")
        declared_size = item.get("size", item.get("byte_size"))
        if declared_size is not None and (
            type(declared_size) is not int or declared_size != byte_size
        ):
            blockers.append("vasp_artifact_size_mismatch")
        remote_sha256 = optional_string(item.get("remote_sha256"))
        if remote_sha256 and remote_sha256.lower() != local_sha256.lower():
            blockers.append("vasp_artifact_hash_mismatch")
        collected.append(
            {
                "name": name,
                "local_path": str(path),
                "remote_path": posixpath.join(remote_workdir, name),
                "local_sha256": local_sha256,
                "remote_sha256": remote_sha256,
                "size": byte_size,
            }
        )
    if not collected:
        blockers.append("vasp_outputs_missing_after_collection")
    observation: JsonDict | None = None
    collected_names = [item["name"] for item in collected]
    if create_observation and not blockers:
        if (
            len(collected_names) != len(expected_artifacts)
            or len(set(collected_names)) != len(collected_names)
            or set(collected_names) != set(expected_artifacts)
        ):
            blockers.append("vasp_collection_artifact_set_mismatch")
        elif any(
            not item["remote_sha256"]
            or re.fullmatch(r"[0-9a-f]{64}", str(item["remote_sha256"])) is None
            for item in collected
        ):
            blockers.append("vasp_collection_remote_hash_missing")
        else:
            try:
                observation = RemoteCollectionObservationV1.issue(
                    engine="vasp",
                    target=normalize_remote_target(target),
                    resolved_remote_workdir=optional_string(result.get("remote_workdir"))
                    or remote_workdir,
                    requested_artifacts=[
                        {"name": name, "role": "raw_output"} for name in expected_artifacts
                    ],
                    artifacts=[
                        {
                            "name": item["name"],
                            "role": "raw_output",
                            "byte_size": item["size"],
                            "local_sha256": item["local_sha256"],
                            "remote_sha256": item["remote_sha256"],
                        }
                        for item in collected
                    ],
                ).model_dump(mode="json")
            except (TypeError, ValueError, ValidationError):
                blockers.append("vasp_collection_observation_invalid")
    collection = {
        "collection_status": "completed" if not blockers else "failed",
        "expected": expected_artifacts,
        "missing": sorted(expected - set(collected_names)),
        "artifacts": collected,
        "local_dir": str(local_dir),
        "remote_workdir": remote_workdir,
        "hash_verification": "sha256",
    }
    if observation is not None and not blockers:
        collection["collection_observation"] = observation
    return collection, sorted(set(blockers))


def _project_facade_collect_vasp_read_only_outputs(*, arguments: JsonDict, project_root: Path, local_dir: Path, remote_workdir: str, expected_artifacts: list[str], checksum_tool, download, resolve_source) -> JsonDict:
    """Read declared VASP outputs one file at a time without remote writes."""

    target = optional_string(arguments.get("target"))
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    remote_root = optional_string(arguments.get("remote_root"))
    if remote_root and (blocker := remote_read_path_blocker(remote_workdir, remote_root=remote_root)):
        return {
            "status": "blocked",
            "result": {"status": "blocked", "blockers": [blocker]},
            "side_effects_executed": False,
            "mutating_side_effects_executed": False,
        }
    resolved_workdir_result = resolve_source(
        target,
        remote_workdir,
        timeout_seconds=timeout_seconds,
        remote_root=remote_root,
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
    artifacts: list[JsonDict] = []
    blockers: list[str] = []
    transfer_results: list[JsonDict] = []

    for name in expected_artifacts:
        remote_path = posixpath.join(remote_workdir, name)
        resolved_result = resolve_source(
            target,
            remote_path,
            timeout_seconds=timeout_seconds,
            remote_root=remote_root,
        )
        if resolved_result.get("status") != "completed" or not resolved_result.get("path"):
            blockers.append(f"remote_artifact_resolution_failed:{name}")
            continue
        resolved_remote_path = str(resolved_result["path"])
        if not remote_path_under(resolved_remote_path, resolved_workdir):
            blockers.append(f"remote_artifact_outside_workdir:{name}")
            continue
        if is_remote_sensitive_content_name(resolved_remote_path):
            blockers.append(f"remote_sensitive_content_forbidden:{name}")
            continue

        local_path = (local_dir / name).resolve(strict=False)
        if not local_path.is_relative_to(local_dir) or not local_path.is_relative_to(project_root):
            blockers.append(f"vasp_local_artifact_outside_project:{name}")
            continue
        if local_path.exists() or local_path.is_symlink():
            try:
                artifacts.append(_project_reuse_collected_file(arguments, local_path, resolved_remote_path, name, checksum_tool=checksum_tool))
            except (OSError, ValueError) as exc:
                blockers.append(str(exc))
            continue

        transfer = download(
            {
                "target": target,
                "remote_root": remote_root,
                "remote_path": resolved_remote_path,
                "local_path": str(local_path),
                "allowed_local_root": str(local_dir),
                "method": "scp",
                "_scp_compress": name == "vasprun.xml",
                "_preserve_vasp_runtime_name": True,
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
        if transfer_status == "timeout":
            blockers.append(f"vasp_artifact_transfer_timeout:{name}")
            continue
        if transfer_status not in {"completed", "ok"} or not local_path.is_file():
            blockers.append(f"vasp_artifact_transfer_failed:{name}")
            continue

        checksum = checksum_tool(
            {
                "location": "remote",
                "remote_root": remote_root,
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
            blockers.append(f"vasp_artifact_hash_read_failed:{name}")
            continue
        if remote_sha256 != local_sha256.lower():
            blockers.append(f"vasp_artifact_hash_mismatch:{name}")
            continue
        try:
            byte_size, readback_sha256 = _project_facade_readback_file_facts(local_path)
        except (OSError, ValueError):
            blockers.append(f"vasp_artifact_readback_failed:{name}")
            continue
        if readback_sha256 != remote_sha256:
            blockers.append(f"vasp_artifact_readback_hash_mismatch:{name}")
            continue
        transfer_artifacts = transfer.get("artifacts")
        transfer_size = (
            transfer_artifacts[0].get("size")
            if isinstance(transfer_artifacts, list)
            and transfer_artifacts
            and isinstance(transfer_artifacts[0], dict)
            else None
        )
        if transfer_size is not None and (
            type(transfer_size) is not int or transfer_size != byte_size
        ):
            blockers.append(f"vasp_artifact_size_mismatch:{name}")
            continue
        artifacts.append(
            {
                "name": name,
                "path": str(local_path),
                "local_sha256": readback_sha256,
                "remote_sha256": remote_sha256,
                "size": byte_size,
                "transfer_status": transfer_status,
            }
        )

    status = (
        "collected" if not blockers and len(artifacts) == len(expected_artifacts) else "blocked"
    )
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
