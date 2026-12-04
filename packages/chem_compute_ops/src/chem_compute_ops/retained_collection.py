"""Project-event-owned daily VASP collection recovery; never grants transport authority."""

from __future__ import annotations

import hashlib
import re
from copy import deepcopy
from pathlib import Path, PurePosixPath
from typing import Any

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)

from chem_compute_ops.output_identity import collected_file_identity
from chem_compute_ops.project_authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
)

_VERSION = "chem.compute.retained-vasp-collection.v1"
_FIELD = "retained_vasp_collection"
_DIGEST = re.compile(r"[0-9a-f]{64}")
_NAME = re.compile(
    r"(?:[A-Za-z0-9_.-]{1,128}|[0-9]{2,3}/(?:POSCAR|CONTCAR|OUTCAR|OSZICAR|vasprun\.xml|vasp\.err))"
)


def _daily_mode(value: Any=None) -> Any:
    return normalize_execution_mode(
        value, default=active_execution_mode() or configured_execution_mode()
    ) in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}


def _trusted_task(arguments: dict[str, Any]) -> Any:
    from chem_compute_ops.project_task_store import latest_task, read_task_authority

    try:
        authority = read_task_authority(arguments)
    except AuthorizationTicketRootPolicyError as exc:
        if exc.code == "evidence_root_not_configured":
            return None
        raise
    if authority is None or not (
        isinstance(authority["payload"].get("record"), dict)
        or _DIGEST.fullmatch(str(authority["payload"].get("event_sha256") or ""))
    ):
        return None
    record = latest_task(arguments)
    if record is None or (
        record.get("event_id") != authority["payload"].get("event_id")
        or record.get("recorded_at_ns") != authority["payload"].get("event_recorded_at_ns")
    ):
        raise ValueError("retained_vasp_collection_event_changed")
    return record


def _relative_path(project: Any, value: Any, *, allow_root: bool=False, check_filesystem: bool=True) -> Any:
    if allow_root and value == ".":
        if check_filesystem:
            assert_no_reparse_path(project, project)
        return project
    if not isinstance(value, str):
        raise ValueError("retained_vasp_collection_path_invalid")
    relative = PurePosixPath(value)
    if (
        relative.is_absolute()
        or not relative.parts
        or relative.as_posix() != value
        or any(part in {".", ".."} for part in relative.parts)
        or "\\" in value
    ):
        raise ValueError("retained_vasp_collection_path_invalid")
    path = project.joinpath(*relative.parts)
    if check_filesystem:
        assert_no_reparse_path(project, path)
        if not path.resolve().is_relative_to(project):
            raise ValueError("retained_vasp_collection_path_invalid")
    return path


def _canonical_collection(project: Any, binding: Any) -> Any:
    directory = _relative_path(project, binding.get("directory_relative"), allow_root=True)
    if not directory.is_dir():
        raise ValueError("retained_vasp_collection_directory_missing")
    entries = binding.get("artifacts")
    expected = binding.get("expected")
    if (
        not isinstance(entries, list)
        or not entries
        or len(entries) > 1024
        or not isinstance(expected, list)
        or any(not isinstance(name, str) or not _NAME.fullmatch(name) for name in expected)
        or len(set(expected)) != len(expected)
    ):
        raise ValueError("retained_vasp_collection_manifest_invalid")
    artifacts = []
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("retained_vasp_collection_manifest_invalid")
        name = item.get("name")
        digest = item.get("sha256")
        size = item.get("bytes")
        if (
            not isinstance(name, str)
            or not _NAME.fullmatch(name)
            or name in {".", ".."}
            or not isinstance(digest, str)
            or not _DIGEST.fullmatch(digest)
            or item.get("remote_sha256") != digest
            or type(size) is not int
            or size < 0
        ):
            raise ValueError("retained_vasp_collection_manifest_invalid")
        path = _relative_path(project, item.get("relative_path"))
        if path != directory / name:
            raise ValueError("retained_vasp_collection_path_invalid")
        artifacts.append(
            {
                "name": name,
                "local_path": str(path),
                "local_sha256": digest,
                "remote_sha256": digest,
                "size": size,
            }
        )
    if len({item["name"] for item in artifacts}) != len(artifacts) or {
        item["name"] for item in artifacts
    } != set(expected):
        raise ValueError("retained_vasp_collection_manifest_invalid")
    collection = {
        "collection_status": "completed",
        "expected": list(expected),
        "missing": [],
        "artifacts": artifacts,
        "local_dir": str(directory),
        "remote_workdir": binding.get("remote_workdir"),
        "hash_verification": "sha256",
    }
    collected_file_identity(collection, project_root=project)
    return directory, collection


def retain_vasp_collection(record: Any, previous: Any, action: Any, result: dict[str, Any], project_root: Any, *, execution_mode: Any=None) -> Any:
    """Derive a private binding solely from a verified current collection result."""
    from chem_compute_ops.project_task_store import _calculation_id

    if record.get("context", {}).get("engine") != "vasp":
        return None
    project = Path(project_root).resolve()
    arguments = {"project_root": str(project), "task_id": record["task_id"]}
    trusted = _trusted_task(arguments)
    if trusted is None or trusted.get("event_id") != previous.get("event_id"):
        return None
    same = record.get("calculation_id") == _calculation_id(previous)
    old = deepcopy(previous.get(_FIELD)) if same else None
    collection = result.get("vasp_collection")
    if (
        not _daily_mode(execution_mode)
        or record.get("context", {}).get("backend") == "local"
        or action not in {"collect", "analyze"}
        or record.get("context", {}).get("engine") != "vasp"
        or not isinstance(collection, dict)
        or collection.get("collection_status") != "completed"
    ):
        return old
    if not record.get("calculation_id"):
        return None
    context = record.get("context", {})
    if not isinstance(context.get("target"), str) or not context["target"].strip():
        return old
    expected = collection.get("expected")
    entries = collection.get("artifacts")
    if collection.get("missing") != [] or not isinstance(entries, list):
        raise ValueError("retained_vasp_collection_incomplete")
    if (
        not isinstance(context.get("remote_workdir"), str)
        or not context["remote_workdir"].startswith("/")
        or collection.get("remote_workdir") != context.get("remote_workdir")
    ):
        raise ValueError("retained_vasp_collection_remote_mismatch")
    raw_directory = Path(str(collection.get("local_dir") or ""))
    assert_no_reparse_path(project, raw_directory)
    directory = raw_directory.resolve()
    if not raw_directory.is_absolute() or not directory.is_relative_to(project):
        raise ValueError("retained_vasp_collection_path_invalid")
    identity = collected_file_identity(collection, project_root=project)
    binding = {
        "version": _VERSION,
        "project_root_sha256": hashlib.sha256(str(project).encode()).hexdigest(),
        "task_id": record["task_id"],
        "calculation_id": record["calculation_id"],
        "target": context.get("target"),
        "remote_workdir": context.get("remote_workdir"),
        "directory_relative": directory.relative_to(project).as_posix(),
        "expected": expected,
        "artifacts": [
            {
                "name": item["name"],
                "relative_path": Path(item.get("local_path") or item.get("path"))
                .relative_to(project)
                .as_posix(),
                "sha256": identity[item["name"]]["sha256"],
                "remote_sha256": item.get("remote_sha256"),
                "bytes": identity[item["name"]]["bytes"],
            }
            for item in entries
        ],
    }
    _canonical_collection(project, binding)
    return binding


def load_retained_vasp_collection(arguments: dict[str, Any]) -> Any:
    """Load only an authority-indexed event's exact current calculation source."""
    from chem_compute_ops.project_task_store import _calculation_id

    if not _daily_mode(arguments.get("execution_mode")) or arguments.get("backend") == "local":
        return None
    record = _trusted_task(arguments)
    if record is None or record.get(_FIELD) is None:
        return None
    binding = deepcopy(record[_FIELD])
    project = Path(arguments["project_root"]).resolve()
    context = record.get("context", {})
    if (
        not isinstance(binding, dict)
        or binding.get("version") != _VERSION
        or context.get("engine") != "vasp"
        or binding.get("project_root_sha256") != hashlib.sha256(str(project).encode()).hexdigest()
        or binding.get("task_id") != record.get("task_id")
        or binding.get("calculation_id") != _calculation_id(record)
        or not re.fullmatch(r"calculation\.[0-9a-f]{64}", str(binding.get("calculation_id")))
        or not isinstance(binding.get("target"), str)
        or not binding["target"].strip()
        or binding.get("target") != context.get("target")
        or binding.get("remote_workdir") != context.get("remote_workdir")
        or any(
            arguments.get(key) is not None and arguments[key] != context.get(key)
            for key in ("target", "remote_workdir")
        )
    ):
        raise ValueError("retained_vasp_collection_binding_mismatch")
    expected = binding.get("expected")
    if (
        not isinstance(expected, list)
        or not expected
        or any(not isinstance(name, str) or not _NAME.fullmatch(name) for name in expected)
        or len(expected) != len(set(expected))
    ):
        raise ValueError("retained_vasp_collection_manifest_invalid")
    directory = _relative_path(
        project, binding.get("directory_relative"), allow_root=True, check_filesystem=False
    )
    explicit_directory = arguments.get("local_dir")
    if explicit_directory is not None:
        requested = Path(str(explicit_directory)).expanduser()
        if not requested.is_absolute():
            requested = project / requested
        if requested != directory:
            assert_no_reparse_path(project, requested)
            if requested.resolve() != directory:
                return None
    if arguments.get("artifact_names") is not None:
        names = arguments["artifact_names"]
        if (
            not isinstance(names, list)
            or any(not isinstance(name, str) for name in names)
            or len(names) != len(set(names))
            or set(names) != set(expected)
        ):
            raise ValueError("retained_vasp_collection_scope_mismatch")
    directory, collection = _canonical_collection(project, binding)
    return directory, collection, binding


def assert_retained_vasp_collection_unchanged(arguments: dict[str, Any], binding: Any) -> None:
    try:
        current = load_retained_vasp_collection(arguments)
    except (ValueError, OSError) as exc:
        raise ValueError("retained_vasp_collection_changed_during_operation") from exc
    if current is None or current[2] != binding:
        raise ValueError("retained_vasp_collection_changed_during_operation")
