"""Independent local workbench lifecycle and durable operation handles.

The task application and file store are injected.  No MCP client, model, or
Codex process participates in a workbench request.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, cast

from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateStorePort,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)

from chem_compute_ops.workbench_catalog import is_expired_development_project

OPERATION_SCOPE = "workbench_operation"
OPERATION_SCHEMA = "chem_compute.workbench.operation.v1"
_MOUNT_RETRY_SECONDS = 30.0
TASK_ACTIONS = frozenset(
    {
        "check",
        "prepare",
        "submit",
        "status",
        "logs",
        "cancel",
        "reconcile",
        "recover",
        "collect",
        "analyze",
        "adopt",
    }
)


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class ProjectApplicationPort(Protocol):
    durable_store: DurableStateStorePort
    authority_context: dict[str, Any]

    def call(self, action: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


@dataclass
class WorkbenchProject:
    root: Path
    files: Any
    application: ProjectApplicationPort
    defaults: dict[str, Any] = field(default_factory=dict)
    capabilities: dict[str, Any] = field(default_factory=dict)
    fields: Any = None

    def __post_init__(self) -> None:
        self.root = self.root.expanduser().resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("project_root_not_directory")
        stat = self.root.stat()
        self.directory_identity = (stat.st_dev, stat.st_ino)
        self.id = "project." + hashlib.sha256(str(self.root).encode()).hexdigest()[:24]

    def assert_identity(self) -> None:
        stat = self.root.stat()
        if self.root.is_symlink() or not self.root.is_dir() or (stat.st_dev, stat.st_ino) != self.directory_identity:
            raise ValueError("project_directory_identity_changed")

    def summary(self) -> dict[str, Any]:
        from .workbench_configuration import public_profile

        return {
            "id": self.id,
            "name": self.root.name,
            "root": str(self.root),
            "backend": self.defaults.get("backend"),
            "target": self.defaults.get("target"),
            "capabilities": self.capabilities,
            "engines": self.capabilities.get("engines", []),
            "profile": public_profile(self),
        }


class OperationStore:
    """Use the existing task authority backend, with its existing CAS/history."""

    def __init__(self, store: DurableStateStorePort, project_id: str) -> None:
        self.store = store
        self.project_id = project_id

    def _key(self, operation_id: str) -> DurableStateKey:
        if len(operation_id) != 32 or any(c not in "0123456789abcdef" for c in operation_id):
            raise ValueError("invalid_operation_id")
        return DurableStateKey(
            scope=OPERATION_SCOPE, entity_id=self.project_id + ":" + operation_id
        )

    def get(self, operation_id: str) -> dict[str, Any] | None:
        record = self.store.read(self._key(operation_id))
        return dict(record.payload) if record else None

    def update(self, operation_id: str, **changes: Any) -> dict[str, Any]:
        key = self._key(operation_id)
        for _ in range(8):
            current = self.store.read(key)
            payload = {
                **(current.payload if current else {}),
                **changes,
                "operation_id": operation_id,
                "project_id": self.project_id,
                "updated_at": utc_now(),
            }
            result = self.store.compare_and_set(
                DurableStateWriteRequest(
                    key=key,
                    schema_ref=OPERATION_SCHEMA,
                    expected_revision=current.revision if current else 0,
                    payload=payload,
                    recorded_at=datetime.now(UTC),
                )
            )
            if result.status is not DurableStateWriteStatus.CONFLICT:
                return payload
        raise RuntimeError("operation_record_conflict")

    def recover(self) -> None:
        # A lost HTTP response must never cause an automatic resubmission.
        reader = getattr(self.store, "read_scope", None)
        if reader is None:
            return
        records = reader(OPERATION_SCOPE, entity_prefix=self.project_id + ":", limit=1000)
        for record in records:
            payload = record.payload
            if payload.get("status") in {"accepted", "running"}:
                action = payload.get("action")
                self.update(
                    payload["operation_id"],
                    status="uncertain" if action in {"submit", "cancel"} else "failed",
                    error={"code": "service_interrupted", "reconcile_required": action == "submit"},
                )


class WorkbenchService:
    def __init__(
        self,
        projects: list[WorkbenchProject],
        *,
        stores: dict[str, DurableStateStorePort],
        evidence_root: Path,
        static_root: Path,
        instance_id: str | None = None,
        poll_seconds: float = 2.0,
        monitor_seconds: float = 30.0,
        monitor_deadline_seconds: float = 86400.0,
        runtime_identity: str = "unversioned",
        project_factory: Callable[[dict[str, Any]], WorkbenchProject] | None = None,
        project_discovery: Callable[[], list[dict[str, Any]]] | None = None,
        project_discovery_errors: list[dict[str, str]] | None = None,
        discovery_seconds: float = 4.0,
    ) -> None:
        self._registry_lock = threading.RLock()
        self._mount_lock = threading.RLock()
        self.projects = {project.id: project for project in projects}
        if len(self.projects) != len(projects):
            raise ValueError("duplicate_workbench_project")
        self.operations = {key: OperationStore(stores[key], key) for key in self.projects}
        self._catalog_rows = {project.id: self._project_row(project) for project in projects}
        self._mount_failures: dict[str, tuple[str, str, float]] = {}
        self.catalog_errors: list[dict[str, str]] = []
        self.project_factory = project_factory
        self.project_discovery = project_discovery
        self._discovery_errors = project_discovery_errors
        self.discovery_seconds = min(5.0, max(3.0, discovery_seconds))
        self._last_discovery = 0.0
        self.evidence_root = evidence_root.resolve(strict=True)
        self.static_root = static_root.resolve(strict=True)
        self.instance_id = instance_id or uuid.uuid4().hex
        self.started_at = utc_now()
        self.runtime_identity = runtime_identity
        self.poll_seconds = max(0.2, poll_seconds)
        self.monitor_seconds = max(1.0, monitor_seconds)
        self.monitor_deadline_seconds = max(1.0, monitor_deadline_seconds)
        self._monitor_offset = 0
        self.events: deque[dict[str, Any]] = deque(maxlen=512)
        self._event_lock = threading.Lock()
        self._sequence = 0
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None
        self._monitor_worker: threading.Thread | None = None
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="workbench-operation")
        self._pending = threading.BoundedSemaphore(16)
        self.heartbeat_at = self.started_at

    def project(self, project_id: str) -> WorkbenchProject:
        with self._registry_lock:
            try:
                project = self.projects[project_id]
            except KeyError:
                raise KeyError("unknown_project") from None
        project.assert_identity()
        return project

    def project_snapshot(self) -> tuple[WorkbenchProject, ...]:
        with self._registry_lock:
            return tuple(self.projects.values())

    def operation_snapshot(self) -> tuple[OperationStore, ...]:
        with self._registry_lock:
            return tuple(self.operations.values())

    def default_project_id(self) -> str | None:
        for project in self.project_snapshot():
            try:
                with self._registry_lock:
                    if self._catalog_rows.get(project.id, {}).get("availability") != "available":
                        continue
                project.assert_identity()
                return project.id
            except (OSError, ValueError):
                continue
        return None

    @staticmethod
    def _project_row(project: WorkbenchProject) -> dict[str, Any]:
        return {"id": project.id, "project_id": project.id, "root": str(project.root),
                "project_root": str(project.root), "name": project.root.name,
                "evidence_root": str(getattr(project.application, "authority_context", {}).get(
                    "evidence_root", getattr(project.files, "evidence_root", ""))),
                "availability": "available", "error": None,
                "directory_identity": {"project_root": str(project.root),
                    "device": project.directory_identity[0], "inode": project.directory_identity[1]}}

    def add_project(self, path: str) -> dict[str, Any]:
        """Mount one explicitly selected local directory in the running hub."""
        if self.project_factory is None:
            raise ValueError("workbench_project_factory_unavailable")
        if not isinstance(path, str) or not path.strip():
            raise ValueError("project_path_required")
        declared = Path(path).expanduser()
        if not declared.is_absolute() or declared.is_symlink() or not declared.is_dir():
            raise ValueError("project_path_requires_existing_local_directory")
        root = declared.resolve(strict=True)
        project_id = "project." + hashlib.sha256(str(root).encode()).hexdigest()[:24]
        with self._mount_lock:
            self.discover_projects()
            with self._registry_lock:
                current = self.projects.get(project_id)
                known = self._catalog_rows.get(project_id)
            if current:
                current.assert_identity()
                return {"status": "already_mounted", "project_id": current.id,
                        "project": self.project_summary(current.id)}
            if known and known.get("availability") != "available":
                raise ValueError(str(known.get("error") or "project_directory_unavailable"))
            row = known or {"root": str(root), "project_root": str(root),
                            "availability": "available"}
            mounted = self._mount_project(row, register=True)
            return {"status": "added", "project_id": mounted.id,
                    "project": self.project_summary(mounted.id)}

    def _mount_project(self, row: dict[str, Any], *, register: bool = False) -> WorkbenchProject:
        with self._mount_lock:
            root = Path(row.get("root") or row["project_root"])
            project_id = "project." + hashlib.sha256(str(root).encode()).hexdigest()[:24]
            with self._registry_lock:
                current = self.projects.get(project_id)
            if current is not None:
                current.assert_identity()
                return current
            if row.get("availability", "available") != "available":
                raise ValueError(str(row.get("error") or "project_directory_unavailable"))
            from .project_identity import assert_project_directory

            if row.get("directory_identity"):
                assert_project_directory(root, row["directory_identity"])
            assert self.project_factory is not None
            project = self.project_factory(row)
            project.assert_identity()
            backend = project.application.durable_store
            mounted_row = {**row, **self._project_row(project)}
            if register:
                from .workbench_catalog import register_project

                mounted_row = register_project(backend, project.root,
                    Path(project.application.authority_context["evidence_root"]))
            operation = OperationStore(backend, project.id)
            with self._registry_lock:
                self.projects[project.id] = project
                self.operations[project.id] = operation
                self._catalog_rows[project.id] = mounted_row
            try:
                from .workbench_configuration import restore_profile

                restore_profile(self, project)
                if self._worker is not None:
                    operation.recover()
                    project.files.reconcile()
            except Exception:
                with self._registry_lock:
                    self.projects.pop(project.id, None)
                    self.operations.pop(project.id, None)
                raise
            self.emit("projects.updated", {"project_ids": sorted(item.id for item in self.project_snapshot())})
            return project

    def discover_projects(self) -> None:
        """Read the existing catalog/authority; never crawl project directories."""
        if self.project_discovery is None:
            return
        with self._mount_lock:
            try:
                rows = self.project_discovery()
            except Exception as exc:
                self.catalog_errors = [{"error": str(exc)[:300]}]
                self._last_discovery = time.monotonic()
                self.emit("catalog.error", self.catalog_errors[0])
                return
            self.catalog_errors = list(self._discovery_errors or [])
            before = self.project_summaries()
            for row in rows:
                project_id = row["project_id"]
                with self._registry_lock:
                    self._catalog_rows[project_id] = dict(row)
                if row.get("availability") != "available":
                    continue
                signature = json.dumps({key: row.get(key) for key in
                    ("root", "evidence_root", "directory_identity")}, sort_keys=True)
                previous_failure = self._mount_failures.get(project_id)
                if (previous_failure and previous_failure[0] == signature
                    and time.monotonic() < previous_failure[2]):
                    with self._registry_lock:
                        self._catalog_rows[project_id].update(availability="unavailable", error=previous_failure[1])
                    continue
                try:
                    self._mount_project(row)
                    self._mount_failures.pop(project_id, None)
                except Exception as exc:
                    self._mount_failures[project_id] = (signature, str(exc)[:300],
                        time.monotonic() + _MOUNT_RETRY_SECONDS)
                    with self._registry_lock:
                        self._catalog_rows[project_id] = {**row, "availability": "unavailable",
                                                          "error": str(exc)[:300]}
            if before != self.project_summaries():
                self.emit("projects.updated", {"project_ids": [row["project_id"] for row in self.project_summaries()]})
            self._last_discovery = time.monotonic()

    def project_summary(self, project_id: str) -> dict[str, Any]:
        with self._registry_lock:
            row = dict(self._catalog_rows[project_id])
            project = self.projects.get(project_id)
        if project is not None and row.get("availability") == "available":
            try:
                project.assert_identity()
                row.update(project.summary(), availability="available", error=None)
            except (OSError, ValueError) as exc:
                row.update(availability="unavailable", error=str(exc)[:300])
        row.setdefault("project_id", row.get("id"))
        row.setdefault("project_root", row.get("root"))
        # Original evidence roots stay in server composition, not in the UI.
        row.pop("evidence_root", None)
        row.pop("directory_identity", None)
        return row

    def project_summaries(self) -> list[dict[str, Any]]:
        with self._registry_lock:
            identifiers = tuple(self._catalog_rows)
        summaries = (self.project_summary(project_id) for project_id in identifiers)
        return [row for row in summaries if not is_expired_development_project(row, self.evidence_root)]

    def task_overview(self, *, limit_per_project: int = 10000) -> dict[str, Any]:
        """Project stored authority fields without source hashing or remote reads."""
        rows: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = list(self.catalog_errors)
        for item in self.project_summaries():
            project_id = item["project_id"]
            if item["availability"] != "available":
                errors.append({"project_id": project_id, "project_root": item["root"], "error": item.get("error")})
                continue
            try:
                project = self.project(project_id)
                store = self.operations[project_id].store
                prefix = hashlib.sha256(str(project.root).encode()).hexdigest() + ":"
                entries = _authority_task_entries(store, prefix, limit_per_project)
                for entry in entries:
                    row = _task_overview_row(entry.payload, entry.recorded_at.isoformat(), self.monitor_seconds)
                    if row is not None:
                        monitor = store.read(DurableStateKey(scope="workbench_monitor",
                            entity_id=project_id + ":" + row["task_id"]))
                        if monitor is not None:
                            row["monitor"] = dict(monitor.payload)
                        rows.append({**row, "project_id": project_id, "project_name": item["name"],
                                     "project_root": str(project.root)})
            except Exception as exc:
                errors.append({"project_id": project_id, "project_root": item["root"], "error": str(exc)[:300]})
        rows.sort(key=lambda row: str(row.get("updated_at") or ""), reverse=True)
        return {"schema_version": "chem_compute.ops.workbench_tasks.v1", "tasks": rows,
                "project_errors": errors, "observed_at": utc_now()}

    def emit(self, event: str, data: dict[str, Any]) -> None:
        with self._event_lock:
            self._sequence += 1
            self.events.append(
                {
                    "id": f"{self.instance_id}:{self._sequence}",
                    "event": event,
                    "data": {**data, "observed_at": utc_now()},
                }
            )

    def event_snapshot(self, cursor: str | None) -> list[dict[str, Any]]:
        with self._event_lock:
            current = f"{self.instance_id}:{self._sequence}"
            if cursor is None or not cursor.startswith(self.instance_id + ":"):
                return [{"id": current, "event": "snapshot", "data": self.health()}]
            try:
                sequence = int(cursor.rsplit(":", 1)[1])
            except ValueError:
                sequence = -1
            if sequence > self._sequence or sequence < self._sequence - len(self.events):
                return [{"id": current, "event": "snapshot", "data": self.health()}]
            return [event for event in self.events if int(event["id"].rsplit(":", 1)[1]) > sequence]

    def health(self) -> dict[str, Any]:
        return {
            "service": "chem-compute-workbench",
            "api_version": "1",
            "instance_id": self.instance_id,
            "runtime_identity": self.runtime_identity,
            "started_at": self.started_at,
            "pid": os.getpid(),
            "heartbeat_at": self.heartbeat_at,
            "status": "stopping" if self._stop.is_set() else "ok",
            "project_ids": sorted(project.id for project in self.project_snapshot()),
            "model_calls": False,
        }

    def arguments(self, project: WorkbenchProject, supplied: dict[str, Any]) -> dict[str, Any]:
        # Local paths come only from the configured project, never the server filesystem.
        forbidden = {
            "project_root",
            "evidence_root",
            "authorization_ticket",
            "ticket_path",
            "codex_thread_id",
            "background_monitor",
            "project_lease_path",
            "lease_id",
            "module",
            "executable",
            "launcher",
            "mpi_type",
            "mpi_library",
            "jobsub",
            "reviewed_slurm_script",
            "reviewed_slurm_script_sha256",
        }
        if forbidden.intersection(supplied) or any(key.startswith("_") for key in supplied):
            raise ValueError("server_managed_argument")
        supplied = dict(supplied)
        if supplied.get("input_path"):
            engine = str(supplied.get("engine") or project.defaults.get("engine") or "").lower()
            field = {
                "md": "tpr_path",
                "gromacs": "tpr_path",
                "ml": "manifest_path",
                "mlip": "manifest_path",
            }.get(engine, "input_file")
            supplied.setdefault(field, supplied.pop("input_path"))
        defaults = dict(project.defaults)
        task_reader = getattr(project.application, "task", None)
        if supplied.get("task_id") and callable(task_reader):
            record = task_reader(str(supplied["task_id"]))
            if record:
                from .project_task_store import CONTEXT_FIELDS

                defaults = {**{key: value for key, value in defaults.items() if key not in CONTEXT_FIELDS},
                    **dict.fromkeys(CONTEXT_FIELDS), **record.get("context", {})}
        arguments = {
            **defaults,
            **supplied,
            "project_root": str(project.root),
            "background_monitor": False,
        }
        local_paths = {
            "input_file",
            "tpr_path",
            "manifest_path",
            "local_bundle_dir",
            "workdir",
            "source_directory",
        }
        for name in local_paths:
            if supplied.get(name):
                arguments[name] = str(self._local_path(project, str(supplied[name])))
        if "structures" in supplied:
            arguments["structures"] = [
                str(self._local_path(project, str(value))) for value in supplied["structures"]
            ]
        if "input_paths" in supplied:
            arguments["input_paths"] = [
                str(self._local_path(project, str(value))) for value in supplied["input_paths"]
            ]
        return arguments

    @staticmethod
    def _local_path(project: WorkbenchProject, relative: str) -> Path:
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts or "\x00" in relative:
            raise ValueError("project_relative_path_required")
        resolved = (project.root / path).resolve()
        if not resolved.is_relative_to(project.root):
            raise ValueError("project_path_escape")
        return resolved

    def call(
        self, project: WorkbenchProject, action: str, supplied: dict[str, Any]
    ) -> dict[str, Any]:
        project.assert_identity()
        arguments = self.arguments(project, supplied)
        return project.application.call(action, arguments)

    def enqueue(
        self, project: WorkbenchProject, task_id: str, action: str, supplied: dict[str, Any]
    ) -> dict[str, Any]:
        if action not in TASK_ACTIONS:
            raise ValueError("unsupported_task_action")
        supplied = dict(supplied)
        if action == "recover":
            supplied.setdefault("new_task_id", "workbench-" + uuid.uuid4().hex[:16])
        arguments = self.arguments(project, {"execute": True, **supplied, "task_id": task_id})
        if not self._pending.acquire(blocking=False):
            raise RuntimeError("operation_queue_full")
        operation_id = uuid.uuid4().hex
        store = self.operations[project.id]
        try:
            receipt = store.update(
                operation_id,
                status="accepted",
                action=action,
                task_id=task_id,
                created_at=utc_now(),
                request_id=arguments.get("request_id"),
            )
            self._executor.submit(self._operate, project, store, operation_id, action, arguments)
        except Exception:
            self._pending.release()
            raise
        return receipt

    def _operate(
        self,
        project: WorkbenchProject,
        store: OperationStore,
        operation_id: str,
        action: str,
        arguments: dict[str, Any],
    ) -> None:
        try:
            store.update(operation_id, status="running", started_at=utc_now())
            self.emit("operation.updated", {"project_id": project.id, "operation_id": operation_id})
            result = project.application.call(action, arguments)
            uncertain = result.get("status") in {"uncertain", "submission_unknown"}
            store.update(
                operation_id,
                status="uncertain" if uncertain else "completed",
                result=result,
                completed_at=utc_now(),
            )
            self.emit("task.updated", {"project_id": project.id, "task_id": arguments["task_id"]})
            self.emit("projection.updated", {"project_id": project.id})
        except Exception as exc:
            store.update(
                operation_id,
                status="uncertain" if action == "submit" else "failed",
                error={"code": type(exc).__name__, "message": str(exc)[:1000]},
                completed_at=utc_now(),
            )
        finally:
            self.emit("operation.updated", {"project_id": project.id, "operation_id": operation_id})
            self._pending.release()

    def start(self) -> None:
        if self._worker:
            return
        self.discover_projects()
        for store in self.operation_snapshot():
            store.recover()
        for project in self.project_snapshot():
            try:
                project.assert_identity()
                project.files.reconcile()
            except (OSError, ValueError) as exc:
                self.emit("project.error", {"project_id": project.id, "code": str(exc)[:300]})
        self._worker = threading.Thread(target=self._watch, name="workbench-observer", daemon=True)
        self._worker.start()
        self._monitor_worker = threading.Thread(
            target=self._monitor, name="workbench-monitor", daemon=True
        )
        self._monitor_worker.start()

    def _watch(self) -> None:
        snapshots: dict[str, dict[str, Any]] = {}
        while not self._stop.is_set():
            self.heartbeat_at = utc_now()
            if time.monotonic() - self._last_discovery >= self.discovery_seconds:
                try:
                    self.discover_projects()
                except Exception as exc:
                    self.emit("catalog.error", {"code": str(exc)[:300]})
            for project in self.project_snapshot():
                try:
                    project.assert_identity()
                    snapshot = project.files.snapshot()
                    previous = snapshots.get(project.id, {})
                    if project.id in snapshots:
                        for path in snapshot.keys() | previous.keys():
                            if snapshot.get(path) != previous.get(path):
                                item = snapshot.get(path, {})
                                self.emit(
                                    "file.changed",
                                    {
                                        "project_id": project.id,
                                        "path": path,
                                        "hash": item.get("hash"),
                                        "deleted": path not in snapshot,
                                    },
                                )
                                if path == ".chem-compute/workbench/projection.json":
                                    self.emit("projection.updated", {"project_id": project.id})
                    snapshots[project.id] = snapshot
                except Exception as exc:
                    self.emit("project.error", {"project_id": project.id, "code": str(exc)[:300]})
            self._stop.wait(self.poll_seconds)

    def _monitor(self) -> None:
        from .workbench_monitor import observe_projects

        while not self._stop.is_set():
            observe_projects(self)
            self._stop.wait(self.monitor_seconds)

    def close(self) -> None:
        self._stop.set()
        if self._worker:
            self._worker.join(timeout=5)
        if self._monitor_worker:
            self._monitor_worker.join(timeout=5)
        # Accepted actions outlive browser connections and finish before clean shutdown.
        self._executor.shutdown(wait=True, cancel_futures=False)


def _task_overview_row(payload: dict[str, Any], recorded_at: str, monitor_seconds: float) -> dict[str, Any] | None:
    """Keep the response small; no input, output, parser-array or log hydration."""
    raw_record = payload.get("record")
    record = raw_record if isinstance(raw_record, dict) else payload
    task_id = record.get("task_id") or payload.get("task_id")
    if not task_id:
        return None
    context = record.get("context") or {}
    observation = record.get("last_observation") or {}
    jobs = record.get("job_ids") or []
    first = str(jobs[0]) if jobs else None
    raw_job = (observation.get("scheduler") or {}).get("jobs", {}).get("lookup_by_job", {}).get(first) or {}
    resources = (observation.get("scheduler_resources") or record.get("scheduler_resources") or {}).get(first) or {}
    times = resources.get("time") or {}
    observed_at = observation.get("observed_at")
    try:
        stale = not observed_at or (datetime.now(UTC) - datetime.fromisoformat(observed_at)).total_seconds() > max(90, monitor_seconds * 3)
    except (ValueError, TypeError):
        stale = True
    stage = record.get("lifecycle_stage") or record.get("stage") or record.get("status") or "unknown"
    state = raw_job.get("JobState") or "Not provided"
    return {"task_id": str(task_id), "title": context.get("display_name") or str(task_id),
            "engine": context.get("engine") or record.get("engine"), "backend": context.get("backend"),
            "target": context.get("target"), "task_family": context.get("task_family"),
            "status": record.get("status") or stage, "stage": stage, "task_phase": stage,
            "job_ids": jobs, "job_id": first, "input_revision": record.get("input_revision"),
            "calculation_id": record.get("calculation_id") or payload.get("calculation_id"),
            "updated_at": recorded_at, "observed_at": observed_at, "stale": stale,
            "state_source": "recorded_task_authority", "recorded_state": stage,
            "submission_uncertain": bool(record.get("submission_uncertain")),
            "scientific_qualification_passed": record.get("scientific_qualification_passed") is True,
            "scientific_qualification": record.get("qualification_ceiling") or "not_qualified",
            "blockers": list(record.get("blockers") or []),
            "scheduler": {"state": state, "job_id": first, "cluster": context.get("target"),
                "observed_at": observed_at, "stale": stale, "source": "recorded_observation",
                "partition": raw_job.get("Partition") or "Not provided", "nodes": raw_job.get("NodeList") or "Not provided",
                "requested": resources.get("requested") or context.get("resources") or "Not provided",
                "allocated": resources.get("allocated") or "Not provided",
                "observed_usage": resources.get("observed_usage") or "Not provided",
                "elapsed": times.get("elapsed") or "Not provided", "submit_time": times.get("submit_utc"),
                "start_time": times.get("start_utc"), "end_time": times.get("end_utc"),
                "time_limit": times.get("time_limit") or "Not provided", "reason": raw_job.get("Reason") or "Not provided",
                "exit_code": raw_job.get("ExitCode") or "Not provided"}}


def _authority_task_entries(store: DurableStateStorePort, prefix: str, limit: int) -> Iterator[Any]:
    reader = getattr(store, "read_scope_page", None)
    if reader is None:
        yield from cast(Any, store).read_scope("daily_task", entity_prefix=prefix, limit=limit)
        return
    after, count = prefix, 0
    while True:
        page = reader("daily_task", after_entity_id=after, limit=500)
        if not page:
            return
        for record in page:
            identifier = record.key.entity_id
            if not identifier.startswith(prefix):
                return
            if identifier <= after:
                raise ValueError("task_authority_page_invalid")
            if count >= limit:
                raise ValueError("project_task_overview_truncated_at_" + str(limit))
            yield record
            after = identifier
            count += 1
        if len(page) < 500:
            return


def sse_encode(event: dict[str, Any]) -> str:
    return f"id: {event['id']}\nevent: {event['event']}\ndata: {json.dumps(event['data'], ensure_ascii=False)}\n\n"
