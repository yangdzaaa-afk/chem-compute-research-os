from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml

try:
    from ..chem_mcp_shared import (
        PROJECT_ROOT,
        JsonDict,
        ToolSpec,
        object_schema,
        optional_string,
    )
except ImportError:  # Installed MCP imports servers as top-level modules.
    from chem_mcp_shared import (  # type: ignore[no-redef]
        PROJECT_ROOT,
        JsonDict,
        ToolSpec,
        object_schema,
        optional_string,
    )

DEFAULT_TICKET_ROOT = PROJECT_ROOT / "examples" / "compute_authorizations"
AUTHORIZATION_TICKET_ROOT_ENV = "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT"
EVIDENCE_ROOT_ENV = "CHEM_COMPUTE_EVIDENCE_ROOT"
PROJECT_ROOT_ENV = "CHEM_COMPUTE_PROJECT_ROOT"
TICKET_ROOT_POLICY_VERSION = "authorization-ticket-root.v1"


class AuthorizationTicketRootPolicyError(ValueError):
    def __init__(self, code: str, *, details: JsonDict | None = None) -> None:
        self.code = code
        self.details = dict(details or {})
        super().__init__(code)


def authorization_context_schema() -> dict[str, object]:
    return {
        "project_root": {"type": "string"},
        "evidence_root": {"type": "string"},
        "ticket_root": {"type": "string"},
    }


_AUTHORIZATION_ROOT_ERROR_MESSAGES = {
    "project_root_not_configured": "Chem Compute project root is not configured.",
    "project_root_invalid": "Chem Compute project root is invalid.",
    "project_root_missing": "Chem Compute project root does not exist.",
    "project_root_reparse_forbidden": "Chem Compute project root cannot be a reparse point.",
    "evidence_root_not_configured": "Authorization evidence root is not configured.",
    "evidence_root_invalid": "Authorization evidence root is invalid.",
    "evidence_root_missing": "Authorization evidence root does not exist.",
    "evidence_root_unavailable": "Authorization evidence root could not be initialized.",
    "evidence_root_reparse_forbidden": "Authorization evidence root cannot be a reparse point.",
    "authorization_ticket_root_invalid": "Authorization ticket root is invalid.",
    "authorization_ticket_root_missing": "Authorization ticket root does not exist.",
    "authorization_ticket_root_unavailable": "Authorization ticket root could not be initialized.",
    "authorization_ticket_root_outside_evidence_root": "Authorization ticket root must be inside the evidence root.",
    "authorization_ticket_root_reparse_forbidden": "Authorization ticket root cannot be a reparse point.",
    "authorization_ticket_path_invalid": "Authorization ticket path is invalid.",
    "authorization_ticket_path_out_of_scope": "Authorization ticket path is outside the approved root.",
    "authorization_ticket_path_reparse_forbidden": "Authorization ticket path cannot cross a reparse point.",
    "authorization_ticket_root_not_directory": "Authorization ticket root is not a directory.",
    "authorization_ticket_path_not_file": "Authorization ticket path is not a file.",
    "authorization_ticket_invalid": "Authorization ticket is invalid.",
    "authorization_ticket_root_binding_missing": "Authorization ticket root binding is missing.",
    "authorization_ticket_root_policy_mismatch": "Authorization ticket root policy does not match.",
    "authorization_ticket_root_binding_mismatch": "Authorization ticket root binding does not match.",
}


def authorization_root_error_payload(
    error: AuthorizationTicketRootPolicyError, arguments: JsonDict | None = None
) -> JsonDict:
    arguments = arguments or {}
    return {
        "contract_version": "chem.mcp.authorization.error.v1",
        "code": error.code,
        "message": _AUTHORIZATION_ROOT_ERROR_MESSAGES.get(
            error.code, "Authorization root policy rejected the request."
        ),
        "retryable": False,
        "details": {
            "configured_root": optional_string(arguments.get("ticket_root"))
            or optional_string(os.environ.get(AUTHORIZATION_TICKET_ROOT_ENV)),
            "evidence_root": optional_string(arguments.get("evidence_root"))
            or optional_string(os.environ.get(EVIDENCE_ROOT_ENV)),
            "project_root": optional_string(arguments.get("project_root"))
            or optional_string(os.environ.get(PROJECT_ROOT_ENV)),
            "configuration_source": (
                "request"
                if any(optional_string(arguments.get(name)) for name in authorization_context_schema())
                else "environment"
            ),
            "policy_loaded": False,
            **error.details,
        },
    }


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="authorization_profile",
            description="Return authorization ticket locations and policy defaults.",
            input_schema=object_schema(authorization_context_schema()),
            handler=authorization_profile,
        ),
        ToolSpec(
            name="authorization_create_ticket",
            description="Create a compute authorization ticket YAML file.",
            input_schema=object_schema(
                {
                    "ticket_id": {"type": "string"},
                    "ticket_root": {"type": "string"},
                    "purpose": {"type": "string"},
                    "operator": {"type": "string"},
                    "target": {"type": "string"},
                    "resource_budget": {"type": "string"},
                    "walltime_budget": {"type": "string"},
                    "allowed_commands": {"type": "array", "items": {"type": "string"}},
                    "expected_artifacts": {"type": "array", "items": {"type": "string"}},
                    "stop_condition": {"type": "string"},
                    "ttl_seconds": {"type": "integer", "minimum": 1, "maximum": 604800},
                    **authorization_context_schema(),
                },
                required=[
                    "purpose",
                    "operator",
                    "target",
                    "resource_budget",
                    "walltime_budget",
                    "allowed_commands",
                    "stop_condition",
                ],
            ),
            handler=authorization_create_ticket,
        ),
        ToolSpec(
            name="authorization_check_ticket",
            description="Check whether a command is allowed by an authorization ticket.",
            input_schema=object_schema(
                {
                    "ticket_path": {"type": "string"},
                    "ticket_id": {"type": "string"},
                    "ticket_root": {"type": "string"},
                    "command": {"type": "string"},
                    "target": {"type": "string"},
                    **authorization_context_schema(),
                }
            ),
            handler=authorization_check_ticket,
        ),
        ToolSpec(
            name="authorization_side_effect_preview",
            description="Classify command side-effect level before execution.",
            input_schema=object_schema(
                {
                    "command": {"type": "string"},
                    "target": {"type": "string"},
                    "backend": {"type": "string"},
                },
                required=["command"],
            ),
            handler=authorization_side_effect_preview,
        ),
        ToolSpec(
            name="authorization_record_execution",
            description="Append an execution result record next to the ticket and optionally to the run registry.",
            input_schema=object_schema(
                {
                    "ticket_path": {"type": "string"},
                    "ticket_root": {"type": "string"},
                    "run_id": {"type": "string"},
                    "command": {"type": "string"},
                    "status": {"type": "string"},
                    "target": {"type": "string"},
                    "job_id": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "return_code": {"type": "integer"},
                    "stdout_summary": {"type": "string"},
                    "stderr_summary": {"type": "string"},
                    "artifact_ids": {"type": "array", "items": {"type": "string"}},
                    "outcome_summary": {"type": "string"},
                    "resource_usage_summary": {"type": "string"},
                    "qualification_status": {"type": "string"},
                    "append_registry": {"type": "boolean"},
                    **authorization_context_schema(),
                },
                required=["ticket_path", "run_id", "command", "status"],
            ),
            handler=authorization_record_execution,
        ),
    ]


def authorization_profile(arguments: JsonDict) -> JsonDict:
    try:
        context = configured_authorization_context(arguments)
        ticket_root, ticket_root_policy_id = configured_approved_ticket_root(arguments)
    except AuthorizationTicketRootPolicyError as error:
        return {
            "status": "blocked",
            "ticket_root": None,
            "ticket_root_exists": False,
            "ticket_root_policy_id": None,
            "blockers": [error.code],
            "error": authorization_root_error_payload(error, arguments),
            "compute_run_registry": None,
            "compute_run_registry_exists": False,
        }
    return {
        "status": "ok",
        "ticket_root": str(ticket_root),
        "project_root": str(context["project_root"]) if context["project_root"] else None,
        "evidence_root": str(context["evidence_root"]),
        "configuration_source": context["configuration_source"],
        "ticket_root_exists": ticket_root.exists(),
        "ticket_root_policy_id": ticket_root_policy_id,
        "compute_run_registry": str(compute_run_registry_path(ticket_root)),
        "compute_run_registry_exists": compute_run_registry_path(ticket_root).exists(),
        "required_fields": [
            "purpose",
            "operator",
            "target",
            "resource_budget",
            "walltime_budget",
            "allowed_commands",
            "expected_artifacts",
            "stop_condition",
            "created_at",
            "expires_at",
        ],
    }


def authorization_create_ticket(arguments: JsonDict) -> JsonDict:
    root, ticket_root_policy_id = resolve_requested_ticket_root(
        arguments.get("ticket_root"), arguments
    )
    root.mkdir(parents=True, exist_ok=True)
    assert_confined_ticket_path(root, approved_root=root, require_directory=True)
    ticket_id = optional_string(arguments.get("ticket_id")) or "auth." + datetime.now(UTC).strftime(
        "%Y%m%d%H%M%S"
    )
    created_at = datetime.now(UTC)
    expires_at = created_at + timedelta(seconds=int(arguments.get("ttl_seconds") or 3600))
    ticket = {
        "authorization_id": ticket_id,
        "purpose": str(arguments["purpose"]),
        "operator": str(arguments["operator"]),
        "target": str(arguments["target"]),
        "resource_budget": str(arguments["resource_budget"]),
        "walltime_budget": str(arguments["walltime_budget"]),
        "allowed_commands": [str(command) for command in arguments["allowed_commands"]],
        "expected_artifacts": [str(item) for item in arguments.get("expected_artifacts") or []],
        "stop_condition": str(arguments["stop_condition"]),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
    }
    path = assert_confined_ticket_path(
        root / f"{safe_filename(ticket_id)}.yaml", approved_root=root
    )
    path.write_text(yaml.safe_dump(ticket, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return {
        "status": "ok",
        "ticket_id": ticket_id,
        "ticket_path": str(path),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "ticket": ticket,
    }


def authorization_check_ticket(arguments: JsonDict) -> JsonDict:
    path, root, ticket_root_policy_id, ticket = resolve_bound_ticket(arguments)
    now = datetime.now(UTC)
    expires_at = parse_timestamp(str(ticket.get("expires_at", "")))
    command = str(arguments.get("command") or "")
    target = optional_string(arguments.get("target"))
    allowed_commands = [str(item) for item in ticket.get("allowed_commands") or []]
    allowed = command_allowed(command, allowed_commands) if command else True
    target_allowed = not target or str(ticket.get("target")) in {target, "any", "*"}
    expired = expires_at is not None and now > expires_at
    status = "authorized" if allowed and target_allowed and not expired else "denied"
    return {
        "status": status,
        "ticket_path": str(path),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "authorization_id": ticket.get("authorization_id"),
        "command": command,
        "command_allowed": allowed,
        "target_allowed": target_allowed,
        "expired": expired,
        "side_effect": classify_side_effect(command),
    }


def validate_authorization_ticket_scope(
    *,
    ticket_path: str,
    command_candidates: list[str],
    target: str | None = None,
    remote_paths: list[str] | None = None,
    resources: JsonDict | None = None,
    expected_artifacts: list[str] | None = None,
    require_stop_condition: bool = True,
    require_exact_command: bool = False,
) -> JsonDict:
    try:
        path, _root, _policy_id, ticket = resolve_bound_ticket({"ticket_path": ticket_path})
    except FileNotFoundError:
        path = Path(ticket_path).resolve()
        return {
            "status": "missing",
            "mode": "file",
            "ticket_path": str(path),
            "blockers": ["authorization_ticket_path_missing"],
        }
    except AuthorizationTicketRootPolicyError as error:
        path = Path(ticket_path).resolve()
        return {
            "status": "denied",
            "mode": "file",
            "ticket_path": str(path),
            "blockers": [error.code],
            "error": authorization_root_error_payload(error),
        }
    now = datetime.now(UTC)
    expires_at = parse_timestamp(str(ticket.get("expires_at", "")))
    expired = expires_at is not None and now > expires_at
    blockers: list[str] = []
    if expired:
        blockers.append("authorization_ticket_expired")

    ticket_target = optional_string(ticket.get("target"))
    target_allowed = (
        not target
        or ticket_target in {"any", "*"}
        or normalize_scope_text(ticket_target) == normalize_scope_text(target)
    )
    if not target_allowed:
        blockers.append("authorization_target_mismatch")

    allowed_commands = [str(item) for item in ticket.get("allowed_commands") or []]
    if require_exact_command:
        exact_allowed = set(allowed_commands)
        command_allowed_result = any(
            candidate in exact_allowed for candidate in command_candidates if candidate
        )
    else:
        command_allowed_result = any(
            command_allowed(candidate, allowed_commands)
            for candidate in command_candidates
            if candidate
        )
    if not command_allowed_result:
        blockers.append("authorization_command_not_allowed")

    scope_text = ticket_scope_text(ticket)
    requested_paths = [
        normalize_path_text(path_value) for path_value in remote_paths or [] if path_value
    ]
    path_scopes = extract_scope_paths(scope_text)
    if requested_paths and not path_scopes:
        blockers.append("authorization_remote_path_scope_missing")
    elif requested_paths:
        out_of_scope = [
            path_value
            for path_value in requested_paths
            if not any(path_in_scope(path_value, scope) for scope in path_scopes)
        ]
        if out_of_scope:
            blockers.append("authorization_remote_path_out_of_scope")

    resource_result = evaluate_resource_scope(ticket, resources or {})
    blockers.extend(resource_result["blockers"])

    artifact_result = evaluate_artifact_scope(ticket, expected_artifacts or [])
    blockers.extend(artifact_result["blockers"])

    stop_condition = optional_string(ticket.get("stop_condition"))
    if require_stop_condition and not stop_condition:
        blockers.append("authorization_stop_condition_missing")

    return {
        "status": "authorized" if not blockers else "denied",
        "mode": "file",
        "ticket_path": str(path),
        "authorization_id": ticket.get("authorization_id"),
        "target": target,
        "ticket_target": ticket_target,
        "target_allowed": target_allowed,
        "command_candidates": command_candidates,
        "allowed_commands": allowed_commands,
        "command_allowed": command_allowed_result,
        "command_match_mode": "exact" if require_exact_command else "compatible",
        "requested_paths": requested_paths,
        "path_scopes": path_scopes,
        "resource_request": resource_result["request"],
        "resource_limits": resource_result["limits"],
        "artifact_request": artifact_result["request"],
        "artifact_allowed": artifact_result["allowed"],
        "stop_condition_present": bool(stop_condition),
        "expired": expired,
        "blockers": blockers,
    }


def authorization_side_effect_preview(arguments: JsonDict) -> JsonDict:
    command = str(arguments["command"])
    return {
        "status": "ok",
        "command": command,
        "target": optional_string(arguments.get("target")),
        "backend": optional_string(arguments.get("backend")),
        "side_effect_level": classify_side_effect(command),
    }


def authorization_record_execution(arguments: JsonDict) -> JsonDict:
    ticket_path, root, ticket_root_policy_id, _ticket = resolve_bound_ticket(arguments)
    authorization = authorization_check_ticket(
        {
            "ticket_path": str(ticket_path),
            "command": str(arguments["command"]),
            "target": arguments.get("target"),
        }
    )
    if authorization.get("status") != "authorized":
        blockers = []
        if authorization.get("expired"):
            blockers.append("authorization_ticket_expired")
        if not authorization.get("command_allowed"):
            blockers.append("authorization_command_not_allowed")
        if not authorization.get("target_allowed"):
            blockers.append("authorization_target_mismatch")
        return {
            "status": "denied",
            "ticket_path": str(ticket_path),
            "ticket_root": str(root),
            "ticket_root_policy_id": ticket_root_policy_id,
            "blockers": blockers,
            "authorization": authorization,
        }
    record = {
        "run_id": str(arguments["run_id"]),
        "ticket_path": str(ticket_path),
        "command": str(arguments["command"]),
        "status": str(arguments["status"]),
        "job_id": optional_string(arguments.get("job_id")),
        "job_ids": [str(item) for item in arguments.get("job_ids") or []],
        "return_code": arguments.get("return_code"),
        "stdout_summary": optional_string(arguments.get("stdout_summary")),
        "stderr_summary": optional_string(arguments.get("stderr_summary")),
        "artifact_ids": [str(item) for item in arguments.get("artifact_ids") or []],
        "outcome_summary": optional_string(arguments.get("outcome_summary")),
        "resource_usage_summary": optional_string(arguments.get("resource_usage_summary")),
        "qualification_status": optional_string(arguments.get("qualification_status")),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "recorded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    record_path = assert_confined_ticket_path(
        ticket_path.with_suffix(".execution.jsonl"),
        approved_root=root,
    )
    with record_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    if bool(arguments.get("append_registry")):
        append_compute_registry(record)
    return {
        "status": "ok",
        "record_path": str(record_path),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "record": record,
    }


def resolve_ticket(arguments: JsonDict) -> Path:
    path, _root, _ticket_root_policy_id, _ticket = resolve_bound_ticket(arguments)
    return path


def resolve_ticket_with_policy(arguments: JsonDict) -> tuple[Path, Path, str]:
    path, root, ticket_root_policy_id, _ticket = resolve_bound_ticket(arguments)
    return path, root, ticket_root_policy_id


def resolve_bound_ticket(arguments: JsonDict) -> tuple[Path, Path, str, JsonDict]:
    approved_root, ticket_root_policy_id = configured_approved_ticket_root(arguments)
    if path := optional_string(arguments.get("ticket_path")):
        candidate = assert_confined_ticket_path(Path(path), approved_root=approved_root)
    else:
        root, _policy_id = resolve_requested_ticket_root(arguments.get("ticket_root"), arguments)
        ticket_id = str(arguments["ticket_id"])
        candidate = assert_confined_ticket_path(
            root / f"{safe_filename(ticket_id)}.yaml",
            approved_root=root,
        )
    if not candidate.exists():
        raise FileNotFoundError(str(candidate))
    if not candidate.is_file():
        raise AuthorizationTicketRootPolicyError("authorization_ticket_path_not_file")
    ticket = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
    if not isinstance(ticket, dict):
        raise AuthorizationTicketRootPolicyError("authorization_ticket_invalid")
    root = validate_ticket_root_binding(
        ticket,
        ticket_path=candidate,
        approved_root=approved_root,
        requested_root=arguments.get("ticket_root"),
        ticket_root_policy_id=ticket_root_policy_id,
        context_arguments=arguments,
    )
    return candidate, root, ticket_root_policy_id, ticket


def validate_ticket_root_binding(
    ticket: JsonDict,
    *,
    ticket_path: Path,
    approved_root: Path,
    requested_root: object,
    ticket_root_policy_id: str,
    context_arguments: JsonDict | None = None,
) -> Path:
    stored_root_value = optional_string(ticket.get("ticket_root"))
    stored_policy_id = optional_string(ticket.get("ticket_root_policy_id"))
    if not stored_root_value or not stored_policy_id:
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_binding_missing")
    if stored_policy_id != ticket_root_policy_id:
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_policy_mismatch")
    stored_root = assert_confined_ticket_path(
        Path(stored_root_value),
        approved_root=approved_root,
        require_directory=True,
    )
    if not ticket_path.is_relative_to(stored_root):
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_binding_mismatch")
    if optional_string(requested_root):
        requested_context = dict(context_arguments or {})
        requested_context["ticket_root"] = requested_root
        resolved_requested_root, requested_policy_id = resolve_requested_ticket_root(
            requested_root, requested_context
        )
        if resolved_requested_root != stored_root or requested_policy_id != ticket_root_policy_id:
            raise AuthorizationTicketRootPolicyError("authorization_ticket_root_binding_mismatch")
    return stored_root


def configured_authorization_context(arguments: JsonDict | None = None) -> JsonDict:
    arguments = arguments or {}
    request_context = any(
        optional_string(arguments.get(name)) for name in authorization_context_schema()
    )
    project_root_value = optional_string(arguments.get("project_root"))
    project_root = resolve_project_root(project_root_value) if project_root_value else None
    evidence_argument = optional_string(arguments.get("evidence_root"))
    evidence_root_value = evidence_argument
    if evidence_root_value is None and project_root_value:
        evidence_env_present = False
        evidence_root_value = None
    elif evidence_root_value is None:
        evidence_env_present = EVIDENCE_ROOT_ENV in os.environ
        evidence_root_value = optional_string(os.environ.get(EVIDENCE_ROOT_ENV))
    else:
        evidence_env_present = False
    if evidence_env_present and not evidence_root_value:
        raise AuthorizationTicketRootPolicyError("evidence_root_not_configured")
    if evidence_root_value:
        evidence_root = Path(evidence_root_value)
    else:
        project_root = project_root or resolve_project_root()
        evidence_root = project_root / ".chem-compute" / "evidence"
        try:
            evidence_root.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise AuthorizationTicketRootPolicyError(
                "evidence_root_unavailable",
                details={"os_error": type(error).__name__},
            ) from error
    if not evidence_root.is_absolute() or ".." in evidence_root.parts:
        raise AuthorizationTicketRootPolicyError("evidence_root_invalid")
    evidence_root = evidence_root.resolve()
    if not evidence_root.exists() or not evidence_root.is_dir():
        raise AuthorizationTicketRootPolicyError("evidence_root_missing")
    if path_is_reparse_point(evidence_root):
        raise AuthorizationTicketRootPolicyError("evidence_root_reparse_forbidden")
    configured_root = optional_string(arguments.get("ticket_root"))
    if configured_root is None and not project_root_value and evidence_argument is None:
        configured_root = optional_string(os.environ.get(AUTHORIZATION_TICKET_ROOT_ENV))
    root = Path(configured_root) if configured_root else evidence_root / "authorization_tickets"
    if not root.is_absolute() or ".." in root.parts:
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_invalid")
    resolved = root.resolve()
    if not resolved.is_relative_to(evidence_root):
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_outside_evidence_root")
    if not resolved.exists() and (not configured_root or request_context):
        try:
            resolved.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise AuthorizationTicketRootPolicyError(
                "authorization_ticket_root_unavailable",
                details={"os_error": type(error).__name__},
            ) from error
    if not resolved.exists() or not resolved.is_dir():
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_missing")
    if path_is_reparse_point(resolved):
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_reparse_forbidden")
    return {
        "project_root": project_root,
        "evidence_root": evidence_root,
        "ticket_root": resolved,
        "configuration_source": "request" if request_context else "environment",
    }


def configured_approved_ticket_root(arguments: JsonDict | None = None) -> tuple[Path, str]:
    base_arguments = dict(arguments or {})
    # ticket_root is a requested child path, never the policy boundary itself.
    base_arguments.pop("ticket_root", None)
    context = configured_authorization_context(base_arguments)
    resolved = context["ticket_root"]
    policy_digest = hashlib.sha256(os.path.normcase(str(resolved)).encode("utf-8")).hexdigest()[:16]
    return resolved, f"{TICKET_ROOT_POLICY_VERSION}:{policy_digest}"


def resolve_project_root(configured_value: str | None = None) -> Path:
    """Resolve the isolated project identity used by implicit local authority roots."""
    configured = configured_value or optional_string(os.environ.get(PROJECT_ROOT_ENV))
    if configured:
        project_root = Path(configured)
    elif PROJECT_ROOT_ENV in os.environ:
        raise AuthorizationTicketRootPolicyError("project_root_not_configured")
    else:
        project_root = Path.cwd()
        repository_root = optional_string(os.environ.get("CHEM_COMPUTE_REPO_ROOT"))
        if repository_root:
            try:
                if project_root.resolve().is_relative_to(Path(repository_root).resolve()):
                    raise AuthorizationTicketRootPolicyError("project_root_not_configured")
            except FileNotFoundError:
                raise AuthorizationTicketRootPolicyError("project_root_invalid") from None
        install_root = optional_string(os.environ.get("CHEM_COMPUTE_INSTALL_ROOT"))
        if install_root:
            try:
                if project_root.resolve() == Path(install_root).resolve():
                    raise AuthorizationTicketRootPolicyError("project_root_not_configured")
            except FileNotFoundError:
                raise AuthorizationTicketRootPolicyError("project_root_invalid") from None
    if not project_root.is_absolute() or ".." in project_root.parts:
        raise AuthorizationTicketRootPolicyError("project_root_invalid")
    try:
        resolved = project_root.resolve(strict=True)
    except FileNotFoundError as error:
        raise AuthorizationTicketRootPolicyError("project_root_missing") from error
    if not resolved.is_dir():
        raise AuthorizationTicketRootPolicyError("project_root_invalid")
    if path_is_reparse_point(resolved):
        raise AuthorizationTicketRootPolicyError("project_root_reparse_forbidden")
    return resolved


def compute_run_registry_path(ticket_root: Path) -> Path:
    """Return the evidence-local execution registry; never write into the source tree."""
    return ticket_root.parent / "COMPUTE_RUN_REGISTRY.md"


def resolve_requested_ticket_root(
    value: object, arguments: JsonDict | None = None
) -> tuple[Path, str]:
    approved_root, ticket_root_policy_id = configured_approved_ticket_root(arguments)
    requested_root = Path(str(value)) if optional_string(value) else approved_root
    resolved = assert_confined_ticket_path(
        requested_root,
        approved_root=approved_root,
        require_directory=True,
    )
    return resolved, ticket_root_policy_id


def assert_confined_ticket_path(
    path: Path,
    *,
    approved_root: Path,
    require_directory: bool = False,
) -> Path:
    if not path.is_absolute() or ".." in path.parts:
        raise AuthorizationTicketRootPolicyError("authorization_ticket_path_invalid")
    lexical_path = Path(os.path.abspath(path))
    if not lexical_path.is_relative_to(approved_root):
        raise AuthorizationTicketRootPolicyError("authorization_ticket_path_out_of_scope")
    assert_no_reparse_path(approved_root, lexical_path)
    resolved = lexical_path.resolve()
    if not resolved.is_relative_to(approved_root):
        raise AuthorizationTicketRootPolicyError("authorization_ticket_path_out_of_scope")
    if require_directory and resolved.exists() and not resolved.is_dir():
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_not_directory")
    return resolved


def assert_no_reparse_path(approved_root: Path, path: Path) -> None:
    current = approved_root
    if path_is_reparse_point(current):
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_reparse_forbidden")
    for part in path.relative_to(approved_root).parts:
        current /= part
        if path_is_reparse_point(current):
            raise AuthorizationTicketRootPolicyError("authorization_ticket_path_reparse_forbidden")


def path_is_reparse_point(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        attributes = getattr(path.lstat(), "st_file_attributes", 0)
    except FileNotFoundError:
        return False
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def command_allowed(command: str, allowed_commands: list[str]) -> bool:
    normalized = " ".join(command.split())
    for allowed in allowed_commands:
        allowed_normalized = " ".join(allowed.split())
        if allowed_normalized == "*" or normalized == allowed_normalized:
            return True
        if allowed_normalized.endswith("*") and normalized.startswith(
            allowed_normalized[:-1].rstrip()
        ):
            return True
    return False


def ticket_scope_text(ticket: JsonDict) -> str:
    parts: list[str] = []
    for key in [
        "target",
        "resource_budget",
        "walltime_budget",
        "stop_condition",
    ]:
        value = ticket.get(key)
        if value:
            parts.append(str(value))
    for key in ["allowed_commands", "expected_artifacts"]:
        for item in ticket.get(key) or []:
            parts.append(str(item))
    return "\n".join(parts)


def extract_scope_paths(text: str) -> list[str]:
    paths: list[str] = []
    candidates: list[str] = []
    for match in re.finditer(r"(?:remote_workdir|remote_path|workdir|path)=([^\r\n]+)", text):
        value = re.split(
            r"\s+(?:artifacts|target|resources|nodes|ntasks|walltime)=",
            match.group(1),
            maxsplit=1,
        )[0]
        candidates.append(value)
    for match in re.finditer(
        r"\boutside\s+(.+?)(?=\s+(?:or|and)\s+|[.;,\r\n]|$)",
        text,
        flags=re.IGNORECASE,
    ):
        candidates.append(match.group(1))
    candidates.extend(
        match.group(0) for match in re.finditer(r"(?:[A-Za-z]:)?/[A-Za-z0-9._~@%+=:,/*-]+", text)
    )
    for candidate in candidates:
        path = normalize_path_text(candidate)
        if path and path not in paths:
            paths.append(path)
    return paths


def normalize_path_text(value: object) -> str:
    text = str(value or "").replace("\\", "/").strip()
    return text.strip("'\"`.,;:)").rstrip()


def normalize_scope_text(value: object) -> str:
    return " ".join(str(value or "").strip().split()).lower()


def path_in_scope(path_value: str, scope: str) -> bool:
    path_text = normalize_path_text(path_value).rstrip("/")
    scope_text = normalize_path_text(scope)
    wildcard = scope_text.endswith("*")
    scope_prefix = scope_text.rstrip("*").rstrip("/")
    if not scope_prefix:
        return False
    if wildcard:
        return path_text == scope_prefix or path_text.startswith(scope_prefix)
    return path_text == scope_prefix or path_text.startswith(scope_prefix + "/")


def evaluate_resource_scope(ticket: JsonDict, resources: JsonDict) -> JsonDict:
    request = {
        "nodes": positive_int(resources.get("nodes")),
        "ntasks": positive_int(resources.get("ntasks") or resources.get("cores")),
        "walltime_seconds": parse_walltime_seconds(optional_string(resources.get("walltime"))),
    }
    budget_text = " ".join(
        [
            str(ticket.get("resource_budget") or ""),
            str(ticket.get("walltime_budget") or ""),
            str(ticket.get("stop_condition") or ""),
        ]
    )
    limits = {
        "nodes": parse_int_limit(budget_text, ["max_nodes", "nodes"]),
        "ntasks": parse_int_limit(budget_text, ["max_ntasks", "ntasks", "tasks", "cores", "cpus"]),
        "walltime_seconds": parse_walltime_limit_seconds(budget_text),
    }
    blockers: list[str] = []
    if request["nodes"] is not None and limits["nodes"] is None:
        blockers.append("authorization_resource_scope_missing")
    elif request["nodes"] is not None and request["nodes"] > limits["nodes"]:
        blockers.append("authorization_resource_budget_exceeded")
    if request["ntasks"] is not None and limits["ntasks"] is None:
        blockers.append("authorization_resource_scope_missing")
    elif request["ntasks"] is not None and request["ntasks"] > limits["ntasks"]:
        blockers.append("authorization_resource_budget_exceeded")
    if request["walltime_seconds"] is not None and limits["walltime_seconds"] is None:
        blockers.append("authorization_walltime_scope_missing")
    elif (
        request["walltime_seconds"] is not None
        and request["walltime_seconds"] > limits["walltime_seconds"]
    ):
        blockers.append("authorization_walltime_budget_exceeded")
    return {
        "request": request,
        "limits": limits,
        "blockers": sorted(set(blockers)),
    }


def evaluate_artifact_scope(ticket: JsonDict, expected_artifacts: list[str]) -> JsonDict:
    request = [str(item) for item in expected_artifacts if str(item)]
    allowed = [str(item) for item in ticket.get("expected_artifacts") or [] if str(item)]
    if not request:
        return {"request": request, "allowed": allowed, "blockers": []}
    if not allowed:
        return {
            "request": request,
            "allowed": allowed,
            "blockers": ["authorization_artifact_scope_missing"],
        }
    allowed_lower = [item.lower() for item in allowed]
    blockers = []
    for artifact in request:
        lower = artifact.lower()
        if "*" in allowed_lower or any(lower in allowed_item for allowed_item in allowed_lower):
            continue
        blockers.append("authorization_artifact_scope_exceeded")
        break
    return {"request": request, "allowed": allowed, "blockers": blockers}


def positive_int(value: object) -> int | None:
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def parse_int_limit(text: str, names: list[str]) -> int | None:
    for name in names:
        pattern = rf"\b{name}\b\s*(?:=|<=|:)?\s*(\d+)"
        match = re.search(pattern, text, flags=re.I)
        if match:
            return int(match.group(1))
    return None


def parse_walltime_limit_seconds(text: str) -> int | None:
    max_match = re.search(r"\bmax_walltime\b\s*(?:=|<=|:)?\s*([0-9:]+)", text, flags=re.I)
    if max_match:
        return parse_walltime_seconds(max_match.group(1))
    minute_match = re.search(r"\b(\d+)\s*(?:minutes?|mins?)\b", text, flags=re.I)
    if minute_match:
        return int(minute_match.group(1)) * 60
    hour_match = re.search(r"\b(\d+)\s*(?:hours?|hrs?)\b", text, flags=re.I)
    if hour_match:
        return int(hour_match.group(1)) * 3600
    return None


def parse_walltime_seconds(value: str | None) -> int | None:
    if not value:
        return None
    text = value.strip()
    if re.fullmatch(r"\d+:\d{2}:\d{2}", text):
        hours, minutes, seconds = [int(part) for part in text.split(":")]
        return hours * 3600 + minutes * 60 + seconds
    if re.fullmatch(r"\d+:\d{2}", text):
        minutes, seconds = [int(part) for part in text.split(":")]
        return minutes * 60 + seconds
    minute_match = re.search(r"\b(\d+)\s*(?:minutes?|mins?)\b", text, flags=re.I)
    if minute_match:
        return int(minute_match.group(1)) * 60
    hour_match = re.search(r"\b(\d+)\s*(?:hours?|hrs?)\b", text, flags=re.I)
    if hour_match:
        return int(hour_match.group(1)) * 3600
    return None


def classify_side_effect(command: str) -> str:
    lower = command.lower()
    if any(word in lower for word in ["rm -rf", "drop table", "scancel", "qdel"]):
        return "P5_dangerous_requires_explicit_text"
    if any(word in lower for word in ["sbatch", "qsub", "vasp_std", "g16", "gmx", "lmp"]):
        return "P4_real_compute_or_scheduler_submit"
    if any(word in lower for word in ["ssh", "scp", "sftp", "rsync", "squeue", "sinfo", "module "]):
        return "P3_remote_or_transfer"
    if any(word in lower for word in ["pytest", "ruff", "compileall", "python", "git"]):
        return "P1_local_process"
    return "P2_local_or_unknown"


def parse_timestamp(text: str) -> datetime | None:
    if not text:
        return None
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def safe_filename(value: str) -> str:
    return "".join(char if char.isalnum() or char in "._-" else "_" for char in value)


def append_compute_registry(record: JsonDict) -> None:
    line = (
        f"| {record['run_id']} | {Path(record['ticket_path']).stem} | mcp.authorization | "
        f"| {record['command']} | {record['recorded_at']} | {record['recorded_at']} | "
        f"{record['status']} | {','.join(record['artifact_ids'])} | MCP recorded execution |\n"
    )
    registry_path = compute_run_registry_path(Path(record["ticket_root"]))
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    with registry_path.open("a", encoding="utf-8") as handle:
        handle.write(line)
