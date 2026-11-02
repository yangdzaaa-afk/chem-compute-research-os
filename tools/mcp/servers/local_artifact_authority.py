"""Shared local artifact destination and current project authority checks."""

from __future__ import annotations

import math
from pathlib import Path

from chem_compute_core.authorization import AuthorizationTicketModel

from servers import authorization as auth


def _archive_path(evidence, value):
    path = Path(value)
    if (
        not path.is_absolute()
        or ".." in path.parts
        or any(ord(c) < 32 or ord(c) == 127 for c in str(path))
    ):
        raise ValueError("ml_publication_path_invalid")
    root = Path(evidence)
    if not path.is_relative_to(root):
        raise ValueError("ml_publication_path_out_of_scope")
    auth.assert_no_reparse_path(Path(path.anchor), path)
    auth.assert_outside_runtime_roots(path)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("ml_publication_path_out_of_scope")
    return path


def archive_destination(value, evidence):
    """Check a validated archive destination model within the external evidence root.

    The caller validates its existing destination DTO before entering here;
    this helper does not select a storage adapter or grant write permission.
    """
    profile, policy = value.profile, value.namespace_policy
    if (
        profile.backend.value != "local_file"
        or profile.target_environment != "local"
        or policy.overwrite_allowed
        or not policy.content_addressed_required
    ):
        raise ValueError("original-state archive requires an immutable local store")
    if not math.isfinite(profile.max_storage_mb):
        raise ValueError("archive store budget must be finite")
    base = _archive_path(evidence, profile.base_uri.removeprefix("file://"))
    if base == evidence:
        raise ValueError("archive store must be a dedicated evidence child")
    return value, base


def current_local_artifact_authority(
    context, ticket_path, *, action, operation, profile_id, files, command, engine="vasp"
):
    """Project current-parent authority for an exact local artifact operation."""
    ticket, lease, lease_path, observed = auth.read_current_project_operation_ticket(
        context, ticket_path
    )
    scope = auth.validate_project_operation_projection(
        ticket,
        lease,
        project_root=context["project_root"],
        action=action,
        operation=operation,
        engine=engine,
    )
    checked = auth.validate_project_lease_scope(
        {**context, "lease_path": str(lease_path)},
        target="local",
        engine=engine,
        operation=operation,
    )
    allowed = lease.get("expected_artifacts")
    expected_id = auth.project_operation_ticket_id(
        lease_id=lease["authorization_id"],
        lease_sha256=ticket["project_lease_sha256"],
        action=action,
        operation=operation,
        target="local",
        remote_paths=[],
        expected_artifacts=files,
        command_candidates=[command],
    )
    if (
        checked.get("status") != "authorized"
        or profile_id not in scope["runner_profile_refs"]
        or type(allowed) is not list
        or any(type(x) is not str for x in allowed)
        or ("*" not in allowed and not set(files).issubset(allowed))
        or ticket.get("authorization_id") != expected_id
        or ticket.get("target") != "local"
        or ticket.get("remote_paths") != []
        or ticket.get("expected_artifacts") != files
        or ticket.get("allowed_commands")
        != auth.project_operation_allowed_commands(
            action=action, operation=operation, command_candidates=[command]
        )
    ):
        raise ValueError("current exact local operation authority denied")
    budget = math.floor(scope["resource_limits"]["max_storage_gb"] * 1024**3)
    projected = AuthorizationTicketModel(
        authorization_ticket_id=expected_id,
        approval_decision_ref="project_lease:"
        + lease["authorization_id"]
        + ":"
        + ticket["project_lease_sha256"],
        side_effect_level="P3",
        allowed_actions=[action],
        runner_profile_refs=[profile_id],
        allowed_commands=[command],
        resource_limits={"storage_bytes": budget},
        target_environment="local",
        stop_conditions=[lease["stop_condition"]],
        expires_at=ticket["expires_at"],
    )
    if auth.read_current_project_operation_ticket(context, ticket_path)[3] != observed:
        raise ValueError("current archive authority changed during resolution")
    return projected, budget


__all__ = ["archive_destination", "current_local_artifact_authority"]
