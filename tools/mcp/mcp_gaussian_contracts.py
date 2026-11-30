"""Gaussian contracts over existing execution ports."""
from __future__ import annotations

import re
from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_operation_values import normalize_remote_target as normalize_remote_target
from mcp_operation_values import optional_string as optional_string
from mcp_remote_admission import (
    remote_action_requires_namespace as remote_action_requires_namespace,
)
from servers.authorization import validate_authorization_ticket_scope, validate_project_lease_scope

REMOTE_SUBMIT_BACKEND_ALIASES = {
    "remote-slurm",
    "remote_slurm",
    "scheduler",
    "slurm",
    "ssh",
}


def compact_gaussian_submit_payload(arguments: JsonDict, payload: JsonDict) -> JsonDict:
    verbose = bool(arguments.get("verbose"))
    include_provenance = verbose or bool(arguments.get("include_provenance"))
    include_execution = verbose or bool(arguments.get("include_execution"))
    include_script_preview = verbose or bool(arguments.get("include_script_preview"))
    compacted = dict(payload)
    compacted["payload_mode"] = "verbose" if verbose else "compact"
    if not include_provenance:
        compacted.pop("provenance", None)
    submission = compacted.get("submission")
    if isinstance(submission, dict):
        compact_submission = dict(submission)
        execution = compact_submission.get("execution")
        if isinstance(execution, dict) and not include_execution:
            compact_submission.pop("execution", None)
            compact_submission["execution_summary"] = {
                key: execution.get(key)
                for key in ["status", "tool_id", "exit_code", "side_effect_level"]
                if key in execution
            }
        elif isinstance(execution, dict) and not include_script_preview:
            compact_execution = dict(execution)
            compact_execution.pop("command_preview", None)
            compact_submission["execution"] = compact_execution
        compacted["submission"] = compact_submission
    return compacted


def normalize_gaussian_task_family(value: str) -> str:
    normalized = value.strip().lower().replace("-", "_")
    aliases = {"single_point": "sp", "optfreq": "opt_freq", "td-dft": "td_dft"}
    return aliases.get(normalized, normalized)


def gaussian_log_name(input_file: str) -> str:
    return re.sub(r"\.(gjf|com)$", ".log", input_file, flags=re.IGNORECASE)


def parse_scheduler_submit_job_id(stdout: str) -> str | None:
    match = re.search(r"(?:Submitted batch job|^|\s)(\d+)", stdout)
    return match.group(1) if match else None


def normalize_remote_submit_backend(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    backend = value.strip().lower()
    if backend in REMOTE_SUBMIT_BACKEND_ALIASES:
        return "remote"
    if backend in {"local", "remote"}:
        return backend
    return None


def validate_gaussian_authorization(arguments: JsonDict, *, action: str) -> JsonDict:
    token = optional_string(arguments.get("authorization_ticket"))
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if token:
        return {
            "status": "missing",
            "mode": "inline_rejected",
            "action": action,
            "blockers": ["authorization_ticket_path_required"],
        }
    project_lease_path = optional_string(arguments.get("project_lease_path"))
    project_operation = optional_string(arguments.get("project_operation"))
    if project_lease_path and project_operation:
        remote_paths = [
            path
            for path in [
                optional_string(arguments.get("remote_workdir")),
                optional_string(arguments.get("scratch_path")),
                optional_string(arguments.get("workdir")),
            ]
            if path
        ]
        return validate_project_lease_scope(
            arguments,
            target=normalize_remote_target(optional_string(arguments.get("target"))),
            engine="gaussian",
            operation=project_operation,
            remote_paths=remote_paths,
            resources=dict(arguments.get("resources") or {}),
        )
    if ticket_path:
        if str(arguments.get("backend") or "remote").lower() == "local" and bool(
            arguments.get("render_only") or arguments.get("dry_run")
        ):
            path = Path(ticket_path).resolve()
            if path.exists():
                return {
                    "status": "authorized",
                    "mode": "file",
                    "action": action,
                    "ticket_path": str(path),
                    "scope_validation": "not_applicable_local_preview",
                }
        remote_paths = [
            path
            for path in [
                optional_string(arguments.get("remote_workdir")),
                optional_string(arguments.get("scratch_path")),
                optional_string(arguments.get("workdir")),
                optional_string(arguments.get("remote_path")),
            ]
            if path
        ]
        return {
            **validate_authorization_ticket_scope(
                ticket_path=ticket_path,
                command_candidates=[action],
                target=normalize_remote_target(optional_string(arguments.get("target"))),
                remote_paths=remote_paths,
                resources=dict(arguments.get("resources") or {}),
                require_remote_namespace=remote_action_requires_namespace(action),
            ),
            "action": action,
        }
    return {"status": "missing", "action": action}


def gaussian_remote_boundary(
    payload: JsonDict,
    *,
    status: str,
    scheduler_completed: bool | None = None,
    side_effect_level: str,
) -> JsonDict:
    return {
        "status": status,
        "scheduler_completed": scheduler_completed,
        "gaussian_normal_termination": None,
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
        "side_effect_level": side_effect_level,
        "warnings": payload.pop("warnings", []),
        "blockers": payload.pop("blockers", []),
        "input_refs": payload.pop("input_refs", []),
        "output_refs": payload.pop("output_refs", []),
        "provenance": {
            "tool_layer": "chem-remote-cluster/transfer",
            "boundary": "remote Gaussian tool result only",
        },
        **payload,
    }
