"""File and scheduler ports used by ordinary project engine adapters.

This composes the existing input staging, daily submission reservation, Slurm
parser, log tail and artifact identity protocols. It never starts MCP or Codex.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, cast

from chem_compute_core.collection_source_attestation import RemoteCollectionObservationV1
from chem_compute_core.file_output import write_new_bytes
from chem_compute_core.runtime_support import (
    JsonDict,
    quote_linux,
    quote_linux_args,
    run_process,
    run_remote_process,
    run_remote_snapshot_process,
)

from chem_compute_ops._file_lock import project_file_lock
from chem_compute_ops.daily_execution import active_queue_guard, submit_daily_script
from chem_compute_ops.project_authorization import (
    assert_no_reparse_path,
    configured_authorization_context,
    record_project_execution,
    validate_project_lease_scope,
)
from chem_compute_ops.project_remote_inputs import scoped_paths, stage_new_remote_files
from chem_compute_ops.project_task_store import latest_task
from chem_compute_ops.remote_artifact_manifest import (
    artifact_manifest_command,
    parse_artifact_manifest,
)
from chem_compute_ops.remote_log_tail import build_remote_log_tail_command, decode_remote_log_tails
from chem_compute_ops.remote_slurm_monitor import remote_slurm_monitor_snapshot


def file_identity(path: Path) -> JsonDict:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return {"sha256": digest.hexdigest(), "bytes": path.stat().st_size}


def source_inputs_current(project: Path, identity: JsonDict) -> bool:
    for relative, expected in identity.items():
        path = project / relative
        try:
            assert_no_reparse_path(project, path)
            if not path.is_file() or file_identity(path)["sha256"] != expected.get("sha256"):
                return False
        except (OSError, ValueError):
            return False
    return bool(identity)


def _blocked(code: str, **values: Any) -> JsonDict:
    return {"status": "blocked", "blockers": [code], "execution_allowed": False,
            "can_submit": False, **values}


def _signature(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode()).hexdigest()


def resource_configuration(arguments: JsonDict) -> JsonDict:
    values = {key: arguments.get(key) for key in (
        "engine", "backend", "target", "remote_root", "remote_workdir", "resources",
        "module", "executable", "launcher", "mpi_type", "mpi_library", "project_lease_path",
        "job_name", "input_file", "jobsub", "deffnm", "scheduler_dependency",
    )}
    input_file = values.get("input_file")
    if input_file:
        values["input_file"] = Path(input_file).name
    if values.get("engine") == "gromacs":
        values["engine"] = "md"
    return values


def project_files_lock(arguments: JsonDict) -> Path:
    context = configured_authorization_context(arguments)
    root = str(Path(arguments["project_root"]).resolve())
    directory = Path(context["evidence_root"]) / "project-file-revisions" / hashlib.sha256(root.encode()).hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    return directory / "project-files"


class ProjectExecutionRuntime:
    """Production file/remote port injected into engine-specific adapters."""

    def __init__(self, *, executor: Any=run_remote_process, transfer: Any=run_process, snapshot_executor: Any=None) -> None:
        def execute(**kwargs: Any) -> Any:
            kwargs.setdefault("expected_outputs", [])
            return executor(**kwargs)
        self.executor = execute
        self._default_executor = execute
        self.snapshot_executor = snapshot_executor or (
            run_remote_snapshot_process if executor is run_remote_process else None
        )
        self.transfer = transfer

    def run_remote_process(self, *args: Any, **kwargs: Any) -> Any:
        return self.executor(*args, **kwargs)

    def run_process(self, *args: Any, **kwargs: Any) -> Any:
        return self.transfer(*args, **kwargs)

    @staticmethod
    def record_daily_execution(*args: Any, **kwargs: Any) -> Any:
        from chem_compute_ops.daily_execution import record_daily_execution
        return record_daily_execution(*args, **kwargs)

    @staticmethod
    def authorization_record_execution(*args: Any, **kwargs: Any) -> Any:
        from chem_compute_ops.project_authorization import authorization_record_execution
        return authorization_record_execution(*args, **kwargs)

    record_project_execution = staticmethod(record_project_execution)
    validate_project_lease_scope = staticmethod(validate_project_lease_scope)

    @staticmethod
    def validate_authorization_ticket_scope(*args: Any, **kwargs: Any) -> Any:
        from chem_compute_ops.project_authorization import validate_authorization_ticket_scope
        return validate_authorization_ticket_scope(*args, **kwargs)

    build_remote_log_tail_command = staticmethod(build_remote_log_tail_command)
    decode_remote_log_tails = staticmethod(decode_remote_log_tails)

    @staticmethod
    def parse_sacct_jobs(*args: Any, **kwargs: Any) -> Any:
        from chem_compute_ops.remote_observation import parse_sacct_jobs
        return parse_sacct_jobs(*args, **kwargs)

    @staticmethod
    def directory_path(*args: Any, **kwargs: Any) -> Any:
        from chem_compute_ops.project_layout import directory_path
        return directory_path(*args, **kwargs)

    def recover_geometry(self, arguments: dict[str, Any], source: Any, record: Any, engine: Any) -> Any:
        from chem_compute_ops.project_recovery import recover_final_geometry

        return recover_final_geometry(self, arguments, source, record, engine)

    def prepare(self, arguments: JsonDict, sources: dict[str, Path], checker: Any) -> JsonDict:
        project = Path(arguments["project_root"]).resolve()
        workdir = Path(arguments["workdir"]).resolve()
        if workdir == project or not workdir.is_relative_to(project):
            return _blocked("prepared_bundle_outside_run")
        lock = project_files_lock(arguments)
        with project_file_lock(lock):
            previous = latest_task(arguments) or {}
            previous_bundle = (previous.get("preparation_plan") or {}).get("local_bundle_dir")
            if previous_bundle and Path(previous_bundle).resolve() == workdir:
                for name, expected in previous.get("input_identity", {}).items():
                    prior_file = workdir / name
                    if not prior_file.is_file() or prior_file.is_symlink() or file_identity(prior_file)["sha256"] != expected.get("sha256"):
                        return _blocked("sealed_bundle_changed_create_next_run")
            contents: dict[str, bytes] = {}
            original: JsonDict = {}
            source_identity: JsonDict = {}
            if not sources or len(sources) > 64:
                return _blocked("source_input_file_count_invalid")
            for name, path in sources.items():
                if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,159}", name):
                    return _blocked("input_basename_invalid")
                path = Path(path)
                assert_no_reparse_path(project, path)
                path = path.resolve()
                if not path.is_relative_to(project) or not path.is_file():
                    return _blocked("source_input_outside_project_or_missing")
                before = path.stat()
                if before.st_size > 128 * 1024 * 1024:
                    return _blocked("input_snapshot_byte_budget_exceeded")
                if sum(len(value) for value in contents.values()) + before.st_size > 256 * 1024 * 1024:
                    return _blocked("input_snapshot_byte_budget_exceeded")
                data = path.read_bytes()
                after = path.stat()
                if (before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                    after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns
                ):
                    return _blocked("source_input_changed_during_prepare")
                contents[name] = data
                original[name] = path
                source_identity[path.relative_to(project).as_posix()] = {
                    "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                }
            if not contents:
                return _blocked("source_input_files_required")
            expected_bundle = arguments.get("_expected_bundle_identity")
            if expected_bundle is not None and expected_bundle != {
                name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                for name, data in contents.items()
            }:
                return _blocked("recovered_input_changed_before_check")
            checks = checker(contents, arguments)
            if checks.get("blockers"):
                return {**checks, "status": "blocked", "can_submit": False,
                        "source_input_identity": source_identity}
            identity = {name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                        for name, data in contents.items()}
            effective = {**arguments, "input_file": checks.get("input_file") or arguments.get("input_file")}
            check_id = "check." + _signature({"inputs": identity,
                "configuration": resource_configuration(effective), "checks": checks})
            plan = {"local_bundle_dir": str(workdir), "source_input_identity": source_identity,
                    "input_identity": identity, "check_id": check_id, "check": checks,
                    "configuration_sha256": _signature(resource_configuration(effective)),
                    "engine_adapter_version": checks.get("engine_adapter_version"),
                    "input_file": checks.get("input_file")}
            if arguments.get("execute") is not True:
                return {**checks, "status": "planned", "can_submit": False,
                        "input_identity": identity, "source_input_identity": source_identity,
                        "preparation_plan": plan, "prepare_executed": False}
            files_written = False
            if workdir.exists():
                if not workdir.is_dir() or workdir.is_symlink() or (
                    {path.name for path in workdir.iterdir()} != set(contents)
                    or any(not path.is_file() or path.is_symlink()
                           or file_identity(path) != identity[path.name] for path in workdir.iterdir())
                ):
                    return _blocked("sealed_bundle_changed_create_next_run")
            else:
                workdir.parent.mkdir(parents=True, exist_ok=True)
                staging = Path(tempfile.mkdtemp(prefix=".chem-input-", dir=workdir.parent))
                try:
                    for name, data in contents.items():
                        write_new_bytes(staging / name, data)
                    if not source_inputs_current(project, source_identity):
                        return _blocked("source_input_changed_during_prepare")
                    # The project lock also serializes cooperative bundle
                    # publication. A conflicting non-cooperative directory is
                    # never replaced, even when empty.
                    if workdir.exists():
                        return _blocked("run_directory_created_during_prepare")
                    os.rename(staging, workdir)
                    files_written = True
                finally:
                    if staging.exists():
                        shutil.rmtree(staging)
            if not source_inputs_current(project, source_identity):
                return _blocked("source_input_changed_during_prepare")
            return {**checks, "status": "prepared", "can_submit": checks.get("can_submit", True),
                    "workdir": str(workdir), "input_file": checks.get("input_file"),
                    "input_identity": identity, "source_input_identity": source_identity,
                    "check_id": check_id, "preparation_plan": plan,
                    "files_written": files_written,
                    "prepare_executed": True, "prepare_stages": {
                        "local_inputs_ready": True, "readback_verified": True,
                        "remote_inputs_staged": False,
                    }, "scientific_qualification_passed": False, "publication_ready": False}

    def check_prepared(self, arguments: JsonDict) -> tuple[JsonDict | None, JsonDict]:
        record = latest_task(arguments) or {}
        plan = record.get("preparation_plan") or {}
        if not plan.get("check_id") or plan.get("check", {}).get("blockers"):
            return _blocked("checked_input_revision_required"), record
        if plan.get("check", {}).get("can_submit") is not True:
            return _blocked("prepared_execution_configuration_incomplete"), record
        if not source_inputs_current(Path(arguments["project_root"]), plan.get("source_input_identity") or {}):
            return _blocked("source_inputs_changed_check_stale", check_stale=True), record
        if plan.get("configuration_sha256") != _signature(resource_configuration(arguments)):
            return _blocked("execution_configuration_changed_check_stale", check_stale=True), record
        bundle = Path(plan["local_bundle_dir"])
        for name, expected in record.get("input_identity", {}).items():
            path = bundle / name
            if path.is_symlink() or not path.is_file() or file_identity(path)["sha256"] != expected.get("sha256"):
                return _blocked("sealed_input_identity_changed"), record
        remote_dependencies = plan.get("check", {}).get("remote_input_identity") or {}
        if remote_dependencies:
            current = self.inspect_dependencies(arguments, list(remote_dependencies),
                plan["check"].get("remote_dependency_roots") or [])
            if current != remote_dependencies:
                return _blocked("remote_input_dependency_changed_check_stale", check_stale=True), record
        return None, record

    def submit(self, arguments: JsonDict, script: str, protected_outputs: list[str]) -> JsonDict:
        failure, record = self.check_prepared(arguments)
        if failure:
            return failure
        if arguments.get("backend", "remote") == "local":
            return _blocked("local_engine_execution_not_configured")
        workdir = str(arguments.get("remote_workdir") or "")
        scoped_paths(arguments, workdir)
        if arguments.get("execute") is not True or arguments.get("dry_run") is True:
            return {"status": "planned", "can_submit": True, "slurm_script": script,
                    "input_identity": record["input_identity"], "submit_executed": False}
        authorization = validate_project_lease_scope(
            arguments, target=arguments.get("target"), engine=arguments["engine"], operation="submit",
            remote_paths=[workdir], resources=dict(arguments.get("resources") or {}),
        )
        if authorization.get("status") != "authorized":
            return _blocked("project_lease_required", authorization=authorization,
                            blockers=authorization.get("blockers") or ["project_lease_required"])
        owner_result = self.executor(target=arguments.get("target"), remote_command="id -un",
            timeout_seconds=30, tool_id="project-owner", side_effect_level="P3_remote_probe")
        owner = str(owner_result.get("stdout") or "").strip()
        if owner_result.get("status") != "completed" or not re.fullmatch(r"[A-Za-z0-9_.-]+", owner):
            return _blocked("remote_user_identity_unavailable")
        bundle = Path((record.get("preparation_plan") or {})["local_bundle_dir"])
        staged = stage_new_remote_files({**arguments, "max_input_file_bytes": 128_000_000,
                                        "_stream_remote_script": True}, self.executor,
            {name: bundle / name for name in record["input_identity"]},
            engine=arguments["engine"], action="project_workbench_stage")
        if staged.get("status") not in {"staged", "prepared", "completed"} or staged.get("blockers"):
            return {**staged, "status": "blocked", "can_submit": False}
        receipt_args = {**arguments, "project_lease_path": authorization["lease_path"],
                        "lease_id": authorization["lease_id"], "operation": "submit",
                        "action": "project_workbench_submit", "task_path": workdir,
                        "remote_paths": [workdir],
                        "run_id": str(arguments.get("run_id") or "project.submit." + uuid.uuid4().hex)}
        started = record_project_execution({**receipt_args, "event": "started", "status": "started"})
        if started.get("status") != "ok":
            return _blocked("project_execution_receipt_failed", authorization=started)
        result = submit_daily_script(
            target=arguments["target"], workdir=workdir, remote_root=arguments["remote_root"],
            script=script, input_hashes={name: item["sha256"] for name, item in record["input_identity"].items()},
            protected_outputs=protected_outputs,
            timeout_seconds=int(arguments.get("timeout_seconds") or 120), executor=self.executor,
            requested_nodes=int((arguments.get("resources") or {}).get("nodes", 1)),
            scheduler_dependency=str(arguments.get("scheduler_dependency") or ""),
            pre_submit_guard=active_queue_guard(workdir, str(arguments.get("logical_task_id") or "")),
        )
        finished = record_project_execution({**receipt_args, "event": "completed" if result.get("job_id") else "failed",
            "status": result["status"], "job_id": result.get("job_id")})
        scheduler_identity = self.capture_scheduler_identity(arguments, result.get("job_id"), owner=owner)
        return {**result, "submit_executed": result.get("submission_performed", False),
                "scheduler_accepted": bool(result.get("job_id") and result.get("submission_performed")),
                "input_identity": record["input_identity"], "staging": staged,
                "execution_record": finished, "scheduler_identity": scheduler_identity,
                "scientific_qualification_passed": False}

    def capture_scheduler_identity(self, arguments: dict[str, Any], job_id: Any, *, owner: Any=None) -> Any:
        workdir = str(arguments.get("remote_workdir") or "")
        if owner is None:
            execution = self.executor(target=arguments.get("target"), remote_command="id -un",
                timeout_seconds=30, tool_id="project-owner", side_effect_level="P3_remote_probe")
            owner = str(execution.get("stdout") or "").strip()
            if execution.get("status") != "completed" or not re.fullmatch(r"[A-Za-z0-9_.-]+", owner):
                owner = None
        scheduler_identity = {"owner": owner, "target": arguments["target"], "workdir": workdir,
                              "job_id": job_id, "submission_received_at_utc": datetime.now(UTC).isoformat()}
        if job_id:
            snapshot = remote_slurm_monitor_snapshot({**arguments, "job_ids": [job_id], "_executor": self.executor,
                                                       "_scheduler_timezone": "UTC"})
            observed = snapshot.get("jobs", {}).get("lookup_by_job", {}).get(job_id) or {}
            observed_owner = str(observed.get("User") or observed.get("UserId") or "").split("(", 1)[0]
            if observed.get("WorkDir") == workdir and observed_owner == owner and observed.get("SubmitTime"):
                scheduler_identity.update(submit_time=observed["SubmitTime"],
                    allocation_epoch=observed.get("allocation_epoch"),
                    identity_observed_at=snapshot.get("observed_at"))
        return scheduler_identity

    def stage_prepared(self, arguments: JsonDict) -> JsonDict:
        failure, record = self.check_prepared(arguments)
        if failure:
            return failure
        bundle = Path(record["preparation_plan"]["local_bundle_dir"])
        return cast(JsonDict, stage_new_remote_files({**arguments, "max_input_file_bytes": 128_000_000,
                                       "_stream_remote_script": True}, self.executor,
            {name: bundle / name for name in record["input_identity"]},
            engine=arguments["engine"], action="project_workbench_stage"))

    def inspect_dependencies(self, arguments: JsonDict, paths: list[str], allowed_roots: list[str]) -> JsonDict:
        """Hash only explicit remote dependencies selected by an engine profile."""
        if not paths or len(paths) > 64 or len(paths) != len(set(paths)):
            raise ValueError("remote_input_dependency_list_invalid")
        groups: dict[tuple[str, str], list[str]] = {}
        for raw in paths:
            path = PurePosixPath(raw)
            if not path.is_absolute() or ".." in path.parts or any(char in raw for char in "\x00\r\n"):
                raise ValueError("remote_input_dependency_path_invalid")
            root = next((root for root in allowed_roots if root.startswith("/") and root != "/"
                         and (raw == root or raw.startswith(root.rstrip("/") + "/"))), None)
            if root is None:
                raise ValueError("remote_input_dependency_outside_configured_roots")
            groups.setdefault((root, str(path.parent)), []).append(path.name)
        identities = {}
        for (root, parent), names in groups.items():
            facts = self._manifest({**arguments, "remote_root": root, "remote_workdir": parent},
                                   names, 16 * 1024 * 1024 * 1024)
            if facts.get("status") == "blocked":
                raise ValueError("remote_input_dependency_identity_unavailable")
            for name, (digest, size) in facts.items():
                identities[str(PurePosixPath(parent) / name)] = {"sha256": digest, "bytes": size}
        return identities

    def observe(self, arguments: JsonDict, log_names: list[str]) -> JsonDict:
        jobs = arguments.get("job_ids") or ([arguments["job_id"]] if arguments.get("job_id") else [])
        if not jobs:
            return _blocked("indexed_scheduler_job_required")
        if arguments.get("execute") is not True:
            return {"status": "planned", "job_ids": jobs, "scheduler_terminal_confirmed": False}
        snapshot = remote_slurm_monitor_snapshot({**arguments, "job_ids": jobs, "_executor": self.executor,
                                                   "_scheduler_timezone": "UTC"})
        lookup = snapshot.get("jobs", {}).get("lookup_by_job", {})
        errors = snapshot.get("jobs", {}).get("errors_by_job", {})
        record = latest_task(arguments) or {}
        expected = record.get("scheduler_identity") or {}
        pending_identity = None
        states, resources = [], {}
        for job in jobs:
            row = lookup.get(str(job))
            if not row or str(job) in errors:
                states.append("UNKNOWN")
                continue
            # Keep observed resource facts visible even when an older task
            # lacks a submission identity. They do not authorize mutations.
            accounting = snapshot.get("jobs", {}).get("accounting_by_job", {}).get(str(job)) or {}
            resources[str(job)] = scheduler_resources({**accounting, **row})
            if not expected:
                errors[str(job)] = {"failure_class": "scheduler_submission_identity_not_bound"}
                states.append("UNKNOWN")
                continue
            owner = str(row.get("User") or row.get("UserId") or "").split("(", 1)[0]
            if row.get("WorkDir") != arguments.get("remote_workdir") or (
                expected.get("owner") and owner != expected["owner"]
            ) or (expected.get("target") and expected["target"] != arguments.get("target")) or (
                expected.get("submit_time") and row.get("SubmitTime") != expected["submit_time"]
            ):
                errors[str(job)] = {"failure_class": "scheduler_job_identity_mismatch"}
                states.append("UNKNOWN")
                continue
            if expected and not expected.get("submit_time"):
                received = expected.get("submission_received_at_utc")
                try:
                    recent = received and 0 <= (datetime.now(UTC) - datetime.fromisoformat(received)).total_seconds() <= 600
                except (ValueError, TypeError):
                    recent = False
                if recent and row.get("SubmitTime"):
                    pending_identity = {**expected, "submit_time": row["SubmitTime"],
                        "allocation_epoch": row.get("allocation_epoch"), "identity_observed_at": snapshot.get("observed_at")}
                else:
                    errors[str(job)] = {"failure_class": "scheduler_submission_identity_not_bound"}
                    states.append("UNKNOWN")
                    continue
            states.append(str(row.get("JobState") or "UNKNOWN"))
        terminal = bool(states) and all(state in {"COMPLETED", "CANCELLED", "FAILED", "TIMEOUT",
            "NODE_FAIL", "OUT_OF_MEMORY", "BOOT_FAIL", "DEADLINE", "OOM"} for state in states)
        if "UNKNOWN" in states:
            status = "unknown"
        elif any(state in {"RUNNING", "COMPLETING", "CONFIGURING"} for state in states):
            status = "running"
        elif terminal:
            status = "completed" if all(state == "COMPLETED" for state in states) else (
                "cancelled" if all(state == "CANCELLED" for state in states) else "failed")
        else:
            status = "pending"
        result = {"status": status, "job_ids": jobs, "scheduler": snapshot,
                  "scheduler_states": states, "scheduler_resources": resources,
                  "scheduler_terminal_confirmed": terminal,
                  "scheduler_identity_verified": bool(states) and "UNKNOWN" not in states,
                  "submission_uncertain": False if all(lookup.get(str(job)) for job in jobs) else record.get("submission_uncertain", False),
                  "observed_at": snapshot.get("observed_at"),
                  "blockers": sorted({str(error.get("failure_class")) for error in errors.values()
                                      if error.get("failure_class")}),
                  "scientific_qualification_passed": False}
        if pending_identity:
            result["scheduler_identity"] = pending_identity
        if arguments.get("include_logs") or arguments.get("include_progress"):
            names = log_names[:4]
            command = build_remote_log_tail_command(workdir=arguments["remote_workdir"],
                names=names, remote_root=arguments["remote_root"])
            # Structured JSON log frames exceed the general command runner's
            # 20k-character display tail. The bounded snapshot transport keeps
            # the complete frame for the existing decoder and checksum checks.
            log_executor = (self.snapshot_executor if self.executor is self._default_executor
                            and self.snapshot_executor is not None else self.executor)
            execution = log_executor(target=arguments.get("target"), remote_command=command,
                timeout_seconds=60, tool_id="project-log-tail", side_effect_level="P3_remote_probe")
            result["logs"] = decode_remote_log_tails(str(execution.get("stdout") or ""), names=names) if (
                execution.get("status") == "completed" and execution.get("exit_code") == 0
            ) else [{"name": name, "status": "unavailable"} for name in names]
        return result

    def collect(self, arguments: JsonDict, names: list[str], *, require_terminal: bool=True) -> JsonDict:
        observation = self.observe(arguments, []) if arguments.get("backend") != "local" and require_terminal else None
        if observation and not observation.get("scheduler_terminal_confirmed"):
            return _blocked("scheduler_terminal_confirmation_required", scheduler=observation)
        workdir = Path(arguments["workdir"]).resolve()
        project = Path(arguments["project_root"]).resolve()
        if not workdir.is_relative_to(project):
            return _blocked("collection_destination_outside_project")
        if arguments.get("execute") is not True:
            return {"status": "planned", "artifact_names": names, "collect_executed": False}
        if arguments.get("backend") == "local":
            present = [name for name in names if (workdir / name).is_file()]
            if not present:
                return _blocked("collected_outputs_missing")
            identity = {name: file_identity(workdir / name) for name in present}
            return {"status": "collected", "output_identity": identity, "output_origin": "local_import",
                    "output_collected": True, "integrity_passed": True, "files_written": False,
                    "collect_executed": True, "artifacts": [{"name": name, "local_path": str(workdir / name),
                    **identity[name]} for name in present]}
        remote = str(arguments["remote_workdir"])
        scoped_paths(arguments, remote)
        maximum = int(arguments.get("max_collection_bytes") or 512 * 1024 * 1024)
        # Discover only the declared allowlist. The canonical manifest protocol
        # then hashes those exact files before and after their transfer.
        probe = "\n".join(["set -euo pipefail", self._remote_workdir_guard(arguments),
            *[f"if test -f {quote_linux(name)} && test ! -L {quote_linux(name)}; then printf '%s\\n' {quote_linux(name)}; fi" for name in names]])
        discovered = self.executor(target=arguments["target"], remote_command="bash -lc " + quote_linux(probe),
            timeout_seconds=60, tool_id="project-artifact-list", side_effect_level="P3_remote_probe")
        if discovered.get("status") != "completed" or discovered.get("exit_code") != 0:
            return _blocked("artifact_discovery_failed", execution=discovered)
        present = str(discovered.get("stdout") or "").splitlines()
        if not present or len(set(present)) != len(present) or any(name not in names for name in present):
            return _blocked("collected_outputs_missing_or_invalid")
        manifest = self._manifest(arguments, present, maximum)
        if isinstance(manifest, dict) and manifest.get("status") == "blocked":
            return manifest
        artifacts, identity = [], {}
        context = configured_authorization_context(arguments)
        temp_parent = Path(context["evidence_root"]) / "collection-staging"
        temp_parent.mkdir(exist_ok=True)
        with (project_file_lock(project_files_lock(arguments)),
              tempfile.TemporaryDirectory(prefix="collect-", dir=temp_parent) as temporary):
            for name, (digest, size) in manifest.items():
                destination = workdir / name
                assert_no_reparse_path(project, destination)
                reused = destination.is_file() and file_identity(destination) == {"sha256": digest, "bytes": size}
                if destination.exists() and not reused:
                    return _blocked("collected_output_conflict:" + name)
                if not reused:
                    staged = Path(temporary) / name
                    copied = self.transfer(command=["scp", "--", f"{arguments['target']}:{remote}/{name}", str(staged)],
                        timeout_seconds=int(arguments.get("timeout_seconds") or 300), workdir=temporary,
                        expected_outputs=[str(staged)],
                        tool_id="scp", env_id="remote:" + arguments["target"], side_effect_level="P2_local_file_write")
                    if copied.get("status") != "completed" or copied.get("exit_code") != 0 or not staged.is_file():
                        return _blocked("artifact_transfer_failed:" + name, execution=copied)
                    if file_identity(staged) != {"sha256": digest, "bytes": size}:
                        return _blocked("artifact_transfer_hash_mismatch:" + name)
                identity[name] = {"sha256": digest, "bytes": size}
                artifacts.append({"name": name, "local_path": str(destination), "local_sha256": digest,
                                  "remote_sha256": digest, "size": size, "reused": reused})
            if self._manifest(arguments, present, maximum) != manifest:
                return _blocked("remote_outputs_changed_during_collection")
            workdir.mkdir(parents=True, exist_ok=True)
            for item in artifacts:
                if not item["reused"]:
                    write_new_bytes(Path(item["local_path"]), (Path(temporary) / item["name"]).read_bytes())
        return {"status": "collected", "output_identity": identity, "output_origin": "collected",
                "output_collected": True, "integrity_passed": True,
                "files_written": any(not item["reused"] for item in artifacts),
                "collection_status": "completed", "collect_executed": True,
                "artifacts": artifacts, "collection": {"collection_status": "completed", "artifacts": artifacts},
                "scheduler_terminal_confirmed": bool(require_terminal), "scientific_qualification_passed": False,
                "remote_collection_observation": RemoteCollectionObservationV1.issue(
                    engine=arguments["engine"], target=arguments["target"], resolved_remote_workdir=remote,
                    requested_artifacts=[{"name": name, "role": "engine_output"} for name in present],
                    artifacts=[{"name": name, "role": "engine_output", "byte_size": item["bytes"],
                                "local_sha256": item["sha256"], "remote_sha256": item["sha256"]}
                               for name, item in identity.items()],
                ).model_dump(mode="json")}

    def _remote_workdir_guard(self, arguments: dict[str, Any]) -> Any:
        return "\n".join([f"root=$(readlink -f -- {quote_linux(arguments['remote_root'])})",
            f"path=$(readlink -f -- {quote_linux(arguments['remote_workdir'])})",
            'case "$path" in "$root"/*) ;; *) exit 64;; esac', 'cd -- "$path"'])

    def _manifest(self, arguments: dict[str, Any], names: Any, maximum: Any) -> Any:
        command = self._remote_workdir_guard(arguments) + "\n" + quote_linux_args(artifact_manifest_command(names, maximum))
        result = self.executor(target=arguments["target"], remote_command="bash -lc " + quote_linux("set -euo pipefail\n" + command),
            timeout_seconds=120, tool_id="project-artifact-manifest", side_effect_level="P3_remote_probe")
        if result.get("status") != "completed" or result.get("exit_code") != 0:
            return _blocked("artifact_manifest_unavailable", execution=result)
        return parse_artifact_manifest(str(result.get("stdout") or ""), filenames=names, max_bytes=maximum)

    def analyze(self, arguments: JsonDict, parser: Any) -> JsonDict:
        record = latest_task(arguments) or {}
        identity = record.get("output_identity") or {}
        if not identity:
            return _blocked("collected_output_identity_required")
        root = Path(arguments["workdir"])
        for name, expected in identity.items():
            path = root / name
            if path.is_symlink() or not path.is_file() or file_identity(path)["sha256"] != expected["sha256"]:
                return _blocked("collected_output_identity_changed:" + name)
        result = parser(root, arguments)
        for name, expected in identity.items():
            if file_identity(root / name)["sha256"] != expected["sha256"]:
                return _blocked("output_changed_during_analysis:" + name)
        parser_contract = result.get("parser_contract") or "project-engine-analysis.v1"
        return {**result, "output_identity": identity, "output_origin": record.get("output_origin"),
                "output_collected": True, "integrity_passed": True,
                "parser_contract": parser_contract,
                "analysis_id": "analysis." + _signature({"outputs": identity, "parser": parser_contract}),
                "scientific_qualification_passed": False, "publication_ready": False}


def scheduler_resources(row: JsonDict) -> JsonDict:
    """Keep requests, allocations, usage and durations separate with raw units."""
    missing = "Not provided"
    source = row.get("detail_source") or "scontrol"
    def utc_value(name: Any) -> Any:
        value = row.get(name)
        if not value or str(value).upper() in {"UNKNOWN", "NONE", "N/A", "(NULL)"}:
            return missing
        return value + "Z" if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", value) else value
    return {
        "source": source,
        "requested": {"cpus": row.get("ReqCPUS", missing), "memory": row.get("ReqMem", missing),
                      "tres": row.get("ReqTRES", missing), "partition": row.get("Partition", missing)},
        "allocated": {"cpus": row.get("AllocCPUS", row.get("NumCPUs", missing)),
                      "nodes": row.get("NodeList", missing), "node_count": row.get("NNodes", row.get("NumNodes", missing)),
                      "tasks": row.get("NTasks", row.get("NumTasks", missing)), "tres": row.get("AllocTRES", missing)},
        "observed_usage": {"max_rss": row.get("MaxRSS", missing), "total_cpu": row.get("TotalCPU", missing)},
        "time": {"submit_utc": utc_value("SubmitTime"), "start_utc": utc_value("StartTime"),
                 "end_utc": utc_value("EndTime"), "elapsed": row.get("Elapsed", row.get("RunTime", missing)),
                 "elapsed_seconds": row.get("ElapsedRaw", missing), "time_limit": row.get("Timelimit", row.get("TimeLimit", missing))},
    }
