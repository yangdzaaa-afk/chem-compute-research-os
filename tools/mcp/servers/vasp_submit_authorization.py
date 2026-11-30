"""Existing VASP mutation and continuation authorization checks."""

from __future__ import annotations

from chem_mcp_shared import JsonDict, normalize_remote_target, optional_string

from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    resolve_bound_ticket,
    validate_authorization_ticket_scope,
    validate_project_lease_scope,
)


def validate_vasp_mutation_authorization(
    arguments: JsonDict,
    *,
    action: str,
    expected_artifacts: list[str],
) -> JsonDict:
    from servers.vasp_values import is_remote_backend, resolve_vasp_backend

    token = optional_string(arguments.get("authorization_ticket"))
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if token:
        return {
            "status": "missing",
            "mode": "inline_rejected",
            "blockers": ["authorization_ticket_path_required"],
        }
    project_operation = optional_string(arguments.get("project_operation"))
    project_lease_path = optional_string(arguments.get("project_lease_path"))
    if project_lease_path and project_operation:
        raw_workdir = str(arguments.get("workdir") or "")
        target = (
            normalize_remote_target(optional_string(arguments.get("target")))
            if optional_string(arguments.get("target"))
            or is_remote_backend(resolve_vasp_backend(arguments))
            else None
        )
        return validate_project_lease_scope(
            arguments,
            target=target,
            engine="vasp",
            operation=project_operation,
            remote_paths=[raw_workdir] if raw_workdir else [],
            resources=dict(arguments.get("resources") or {}),
            expected_artifacts=expected_artifacts,
        )
    if ticket_path:
        raw_workdir = str(arguments.get("workdir") or "")
        workdir_candidates = [raw_workdir]
        slash_workdir = raw_workdir.replace("\\", "/")
        if slash_workdir != raw_workdir:
            workdir_candidates.append(slash_workdir)
        command_candidates = [action]
        for workdir in workdir_candidates:
            command_candidates.append(f"{action} workdir={workdir}")
        target = (
            normalize_remote_target(optional_string(arguments.get("target")))
            if optional_string(arguments.get("target"))
            or is_remote_backend(resolve_vasp_backend(arguments))
            else None
        )
        return validate_authorization_ticket_scope(
            ticket_path=ticket_path,
            command_candidates=command_candidates,
            target=target,
            remote_paths=[raw_workdir] if raw_workdir else [],
            resources=dict(arguments.get("resources") or {}),
            expected_artifacts=expected_artifacts,
            require_remote_namespace=is_remote_backend(resolve_vasp_backend(arguments)),
        )
    return {"status": "missing"}


def validate_vasp_continuation_staging_authorization(
    arguments: JsonDict,
    *,
    action: str,
    expected_artifacts: list[str],
) -> JsonDict:
    """Require the approved ticket-root binding before local staging can write."""

    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if not ticket_path:
        return {"status": "missing", "blockers": ["authorization_ticket_path_required"]}
    ticket_arguments: JsonDict = {"ticket_path": ticket_path}
    if ticket_root := optional_string(arguments.get("ticket_root")):
        ticket_arguments["ticket_root"] = ticket_root
    try:
        resolved_ticket, root, policy_id, _ticket = resolve_bound_ticket(ticket_arguments)
    except (AuthorizationTicketRootPolicyError, FileNotFoundError, OSError, ValueError) as exc:
        return {
            "status": "denied",
            "mode": "ticket_root_bound_file",
            "blockers": [str(exc)],
        }

    scoped_arguments = dict(arguments)
    scoped_arguments["authorization_ticket_path"] = str(resolved_ticket)
    authorization = validate_vasp_mutation_authorization(
        scoped_arguments,
        action=action,
        expected_artifacts=expected_artifacts,
    )
    authorization["ticket_root"] = str(root)
    authorization["ticket_root_policy_id"] = policy_id
    return authorization
