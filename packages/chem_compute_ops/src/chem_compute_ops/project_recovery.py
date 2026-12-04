"""Local final-geometry continuation through the existing run and task store."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from chem_compute_core.file_output import write_new_bytes

from chem_compute_ops._file_lock import project_file_lock
from chem_compute_ops.output_identity import _read
from chem_compute_ops.project_authorization import (
    assert_no_reparse_path,
    configured_authorization_context,
)
from chem_compute_ops.project_execution import file_identity, project_files_lock
from chem_compute_ops.project_layout import update_overview
from chem_compute_ops.project_task_store import (
    CONTEXT_FIELDS,
    _calculation_id,
    _record_workbench_projection,
    latest_task,
    read_task_record,
    save_task_event,
    task_recovery_card,
)
from chem_compute_ops.task_record_storage import task_record_receipt, task_record_ref


def _identity(contents: Any) -> Any:
    return {name: {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
            for name, raw in contents.items()}


def _verified(path: Any, expected: Any, *, code: Any) -> Any:
    raw = _read(path)
    if hashlib.sha256(raw).hexdigest() != expected.get("sha256") or (
        expected.get("bytes") is not None and len(raw) != expected["bytes"]
    ):
        raise ValueError(code)
    return raw


def _unchanged_parent(source: Any, parent: Any, input_identity: Any, output_name: Any, output_identity: Any) -> None:
    current = latest_task(source) or {}
    if (_calculation_id(current) != _calculation_id(parent)
        or current.get("input_identity") != input_identity
        or current.get("output_identity", {}).get(output_name) != output_identity):
        raise ValueError("recovery_parent_identity_changed")


def recover_final_geometry(runtime: Any, arguments: dict[str, Any], source: Any, record: Any, engine: Any) -> Any:
    if arguments.get("recovery_mode") != "final_geometry":
        raise ValueError("native_recovery_mode_not_supported")
    if engine.engine_id not in {"vasp", "gaussian"}:
        raise ValueError("native_final_geometry_recovery_not_supported_for_engine")
    new_id = str(arguments.get("new_task_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", new_id) or new_id == record["task_id"]:
        raise ValueError("new_task_identity_required")
    project = Path(source["project_root"]).resolve()
    parent = Path((record.get("preparation_plan") or {}).get("local_bundle_dir") or source["workdir"])
    child = Path(arguments["_recovery_workdir"]).resolve()
    assert_no_reparse_path(project, parent)
    assert_no_reparse_path(project, child)
    if (not parent.resolve().is_relative_to(project) or not child.is_relative_to(project)
        or child == parent.resolve()):
        raise ValueError("new_recovery_directory_required_inside_project")
    remote = arguments.get("new_remote_workdir")
    if source.get("backend", "remote") != "local":
        remote_root = str(source.get("remote_root") or "")
        if (not remote_root.startswith("/") or not str(remote or "").startswith(remote_root.rstrip("/") + "/")
            or ".." in Path(str(remote or "")).parts or remote == source.get("remote_workdir")):
            raise ValueError("new_remote_workdir_in_project_required")
    next_args = {key: source[key] for key in CONTEXT_FIELDS if key in source and key not in {
        "workdir", "local_bundle_dir", "remote_workdir", "scheduler_workdir", "array_task_index",
        "source_directory", "input_path", "input_paths", "candidate_source", "neb_path",
        "restart_files", "restart_identity", "electronic_restart_mode", "remote_input_sources", "expected_remote_hashes",
    }}
    next_args.update(project_root=str(project), task_id=new_id, workdir=str(child), local_bundle_dir=str(child),
        remote_workdir=remote, logical_task_id=source.get("logical_task_id") or record["task_id"],
        execute=arguments.get("execute") is True, recovery_mode="final_geometry")
    if latest_task(next_args):
        raise ValueError("recovery_child_task_already_exists")
    original_identity = record.get("input_identity") or {}
    output_name = engine.recovery_artifact_name(source)
    output_identity = (record.get("output_identity") or {}).get(output_name)
    if record.get("output_origin") != "collected" or not output_identity:
        raise ValueError("collected_final_geometry_identity_required:" + output_name)
    if not original_identity:
        raise ValueError("recovery_original_inputs_missing")
    evidence = Path(configured_authorization_context(source)["evidence_root"])
    scratch_root = evidence / "recovery-staging"
    scratch_root.mkdir(exist_ok=True)
    with project_file_lock(project_files_lock(source)):
        originals = {}
        for name, expected in original_identity.items():
            if Path(name).name != name:
                raise ValueError("native_recovery_input_basename_required")
            originals[name] = _verified(parent / name, expected, code="recovery_original_input_identity_changed")
        if sum(map(len, originals.values())) > 256_000_000:
            raise ValueError("recovery_input_copy_budget_exceeded")
        output = _verified(parent / output_name, output_identity, code="recovery_output_identity_changed")
        with tempfile.TemporaryDirectory(prefix="geometry-", dir=scratch_root) as temporary:
            selected = Path(temporary) / output_name
            write_new_bytes(selected, output)
            contents = engine.final_geometry_inputs(originals, selected, source)
        if not contents:
            raise ValueError("recovery_original_inputs_missing")
        name = "POSCAR" if engine.engine_id == "vasp" else Path(str(source["input_file"])).name
        next_args.update(input_file=name, input_path=str(child / name),
                         input_paths=[str(child / item) for item in contents])
        if engine.engine_id == "vasp":
            next_args["source_directory"] = str(child)
        checks = engine.check(contents, next_args)
        if checks.get("blockers"):
            return {**checks, "status": "blocked", "can_submit": False, "task_id": new_id}
        identity = _identity(contents)
        lineage = {"parent_task_id": record["task_id"], "parent_calculation_id": _calculation_id(record),
            "parent_task_record_ref": task_record_ref(record), "parent_input_revision": record.get("input_revision"),
            "recovery_mode": "final_geometry", "reason": arguments.get("input_revision_reason") or "observed_final_geometry",
            "parent_input_identity": original_identity,
            "source_artifact": {"name": output_name, "relative_path": str((parent / output_name).relative_to(project)),
                                **output_identity}, "child_input_identity": identity}
        _unchanged_parent(source, record, original_identity, output_name, output_identity)
        for item, expected in original_identity.items():
            _verified(parent / item, expected, code="recovery_original_input_identity_changed")
        _verified(parent / output_name, output_identity, code="recovery_output_identity_changed")
        if arguments.get("execute") is not True:
            return {"status": "planned", "task_id": new_id, "new_workdir": str(child),
                    "new_remote_workdir": remote, "input_identity": identity, "lineage": lineage,
                    "can_submit": False, "submission_performed": False}
        child.parent.mkdir(parents=True, exist_ok=True)
        if child.exists():
            if child.is_symlink() or not child.is_dir() or set(path.name for path in child.iterdir()) != set(contents) or any(
                not (child / item).is_file() or (child / item).is_symlink() or file_identity(child / item) != expected
                for item, expected in identity.items()
            ):
                raise ValueError("recovery_destination_content_mismatch")
        else:
            staging = Path(tempfile.mkdtemp(prefix=".chem-recovery-", dir=child.parent))
            try:
                for item, raw in contents.items():
                    write_new_bytes(staging / item, raw)
                if child.exists():
                    raise ValueError("recovery_directory_created_during_operation")
                os.rename(staging, child)
            finally:
                if staging.exists():
                    shutil.rmtree(staging)
    # Reuse the ordinary fixed-bundle checker. Its expected byte map prevents
    # another writer from changing the child between publication and checking.
    next_args["_expected_bundle_identity"] = identity
    prepared = runtime.prepare(next_args, {item: child / item for item in contents}, engine.check)
    if prepared.get("status") != "prepared":
        return {**prepared, "task_id": new_id, "lineage": lineage}
    prepared["lineage"] = lineage
    prepared["preparation_plan"]["lineage"] = lineage
    with project_file_lock(project_files_lock(source)):
        _unchanged_parent(source, record, original_identity, output_name, output_identity)
        for item, expected in original_identity.items():
            _verified(parent / item, expected, code="recovery_original_input_identity_changed")
        _verified(parent / output_name, output_identity, code="recovery_output_identity_changed")
        reference = save_task_event(next_args, action="prepare", result=prepared, expected_record={})
    saved = read_task_record(reference, next_args)
    result = {**prepared, "task_id": new_id, "calculation_id": _calculation_id(saved),
        **task_record_receipt(reference), "event_id": saved["event_id"], "task_card": task_recovery_card(saved),
        "remote_workdir": remote, "submission_performed": False}
    update_overview(next_args)
    return _record_workbench_projection(next_args, action="prepare", result=result)
