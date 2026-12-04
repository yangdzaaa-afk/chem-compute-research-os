"""Expose the existing project lease/profile entry points without MCP."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest
from chem_compute_core.runtime_support import run_remote_process

from .project_authorization import (
    authorization_check_project_lease,
    authorization_create_project_lease,
    configured_approved_ticket_root,
    project_authorization_scope,
    tools,
)

_PROFILE_FIELDS = {
    "backend",
    "target",
    "remote_root",
    "resources",
    "module",
    "executable",
    "launcher",
    "mpi_type",
    "execution_mode",
    "lease_id",
    "jobsub",
}
_LEASE_FIELDS = {
    "target",
    "remote_root",
    "engines",
    "resource_budget",
    "walltime_budget",
    "resource_limits",
    "runner_profile_refs",
    "max_concurrent_nodes",
    "allowed_operations",
    "expected_artifacts",
    "purpose",
    "operator",
    "expires_at",
    "project_end_at",
    "ttl_seconds",
    "stop_condition",
}


def public_profile(project: Any) -> dict[str, Any]:
    return {key: value for key, value in project.defaults.items() if key in _PROFILE_FIELDS}


def _project_evidence(project: Any, fallback: Any) -> Any:
    return getattr(project.application, "authority_context", {}).get("evidence_root", fallback)


def configuration_snapshot(project: Any, evidence_root: Any) -> dict[str, Any]:
    arguments = {
        **project.defaults,
        "project_root": str(project.root),
        "evidence_root": str(_project_evidence(project, evidence_root)),
    }
    leases = []
    blockers = []
    with project_authorization_scope(str(project.root), read_only=True):
        try:
            directory, _ = configured_approved_ticket_root(arguments)
            for path in sorted(directory.glob("*.lease.yaml"))[:1000]:
                if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
                    continue
                lease = yaml.safe_load(path.read_text(encoding="utf-8"))
                if not isinstance(lease, dict) or lease.get("project_root") != str(project.root):
                    continue
                leases.append(
                    {
                        "lease_id": lease.get("authorization_id"),
                        **{key: value for key, value in lease.items() if key in _LEASE_FIELDS},
                    }
                )
        except (ValueError, OSError) as exc:
            blockers.append(str(exc))
    schema = next(
        tool.input_schema for tool in tools() if tool.name == "authorization_create_project_lease"
    )
    # Server-owned local paths are not a configuration form field.
    schema = {
        **schema,
        "properties": {
            key: value for key, value in schema["properties"].items() if key in _LEASE_FIELDS
        },
    }
    return {
        "profile": public_profile(project),
        "leases": leases,
        "lease_schema": schema,
        "blockers": blockers,
    }


def configure_project(service: Any, project: Any, action: str, supplied: dict[str, Any]) -> dict[str, Any]:
    arguments = {
        **project.defaults,
        "project_root": str(project.root),
        "evidence_root": str(_project_evidence(project, service.evidence_root)),
    }
    with project_authorization_scope(str(project.root)):
        if action == "check":
            return authorization_check_project_lease(arguments)
        if action == "probe":
            target = project.defaults.get("target")
            if not target:
                return {"status": "blocked", "blockers": ["remote_target_not_configured"]}
            result = run_remote_process(
                target=str(target),
                remote_command="id -un; pwd",
                timeout_seconds=15,
                tool_id="workbench-connection-probe",
                side_effect_level="P3_remote_probe",
            )
            return {
                "status": "ok" if result.get("status") == "completed" else "blocked",
                "target": target,
                "returncode": result.get("exit_code"),
                "stdout": str(result.get("stdout", ""))[:2000],
                "stderr": str(result.get("stderr", ""))[:2000],
            }
        if action == "create":
            unknown = set(supplied) - _LEASE_FIELDS
            if unknown:
                raise ValueError("unsupported_lease_fields:" + ",".join(sorted(unknown)))
            result = authorization_create_project_lease(
                {
                    **supplied,
                    "lease_id": "workbench." + uuid.uuid4().hex,
                    "project_root": str(project.root),
                    "evidence_root": str(_project_evidence(project, service.evidence_root)),
                }
            )
            if result.get("status") != "ok":
                return result
            selected = {"lease_id": result["lease_id"]}
        elif action == "select":
            selected = supplied
            if not selected.get("lease_id") or set(selected) - {"lease_id", "resources"}:
                raise ValueError("lease_id_and_optional_resources_required")
        else:
            raise ValueError("unsupported_configuration_action")
        check_arguments = {
            "project_root": str(project.root),
            "evidence_root": str(_project_evidence(project, service.evidence_root)),
            "lease_id": selected["lease_id"],
        }
        if selected.get("resources") is not None:
            check_arguments["resources"] = selected["resources"]
        checked = authorization_check_project_lease(check_arguments)
        if checked.get("status") != "authorized":
            return checked
        lease_path = checked["lease_path"]
        lease = yaml.safe_load(Path(lease_path).read_text(encoding="utf-8"))
        profile = {
            **project.defaults,
            "lease_id": selected["lease_id"],
            "project_lease_path": lease_path,
            "target": lease["target"],
            "remote_root": lease.get("remote_root"),
        }
        if selected.get("resources") is not None:
            profile["resources"] = selected["resources"]
        store = service.operations[project.id].store
        key = DurableStateKey(scope="workbench_profile", entity_id=project.id)
        current = store.read(key)
        receipt = store.compare_and_set(
            DurableStateWriteRequest(
                key=key,
                schema_ref="chem_compute.workbench.profile.v1",
                expected_revision=current.revision if current else 0,
                payload={"project_root": str(project.root), "profile": profile},
                recorded_at=datetime.now(UTC),
            )
        )
        if receipt.status.value == "conflict":
            raise ValueError("project_profile_changed_concurrently")
        project.defaults = profile
        project.application.configuration.update(profile)
        service.emit("project.updated", {"project_id": project.id})
        return {
            "status": "ok",
            "profile": public_profile(project),
            "lease_id": selected["lease_id"],
        }


def restore_profile(service: Any, project: Any) -> None:
    if project.defaults.get("project_lease_path"):
        return
    store = service.operations[project.id].store
    record = store.read(DurableStateKey(scope="workbench_profile", entity_id=project.id))
    if not record:
        return
    if record.payload.get("project_root") != str(project.root):
        raise ValueError("workbench_profile_project_identity_mismatch")
    project.defaults.update(record.payload["profile"])
    project.application.configuration.update(project.defaults)
