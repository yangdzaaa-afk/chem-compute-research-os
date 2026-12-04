from __future__ import annotations

import hashlib
import json
import math
import os
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from functools import wraps
from pathlib import Path, PurePosixPath
from typing import Any

import yaml
from chem_compute_core.runtime_support import (
    PROJECT_ROOT,
    JsonDict,
    ToolSpec,
    object_schema,
    optional_string,
)

from chem_compute_ops.project_authorization_scope import (
    _declared_excluded_nodes as _declared_excluded_nodes,
)
from chem_compute_ops.project_authorization_scope import (
    classify_side_effect as classify_side_effect,
)
from chem_compute_ops.project_authorization_scope import (
    command_allowed as command_allowed,
)
from chem_compute_ops.project_authorization_scope import (
    evaluate_artifact_scope as evaluate_artifact_scope,
)
from chem_compute_ops.project_authorization_scope import (
    evaluate_resource_scope as evaluate_resource_scope,
)
from chem_compute_ops.project_authorization_scope import (
    extract_scope_paths as extract_scope_paths,
)
from chem_compute_ops.project_authorization_scope import (
    normalize_path_text as normalize_path_text,
)
from chem_compute_ops.project_authorization_scope import (
    normalize_scope_text as normalize_scope_text,
)
from chem_compute_ops.project_authorization_scope import (
    parse_int_limit as parse_int_limit,
)
from chem_compute_ops.project_authorization_scope import (
    parse_resource_memory_mb as parse_resource_memory_mb,
)
from chem_compute_ops.project_authorization_scope import (
    parse_timestamp as parse_timestamp,
)
from chem_compute_ops.project_authorization_scope import (
    parse_walltime_limit_seconds as parse_walltime_limit_seconds,
)
from chem_compute_ops.project_authorization_scope import (
    parse_walltime_seconds as parse_walltime_seconds,
)
from chem_compute_ops.project_authorization_scope import (
    path_in_scope as path_in_scope,
)
from chem_compute_ops.project_authorization_scope import (
    positive_int as positive_int,
)
from chem_compute_ops.project_authorization_scope import (
    safe_filename as safe_filename,
)
from chem_compute_ops.project_authorization_scope import (
    ticket_scope_text as ticket_scope_text,
)

DEFAULT_TICKET_ROOT = PROJECT_ROOT / "examples" / "compute_authorizations"
AUTHORIZATION_TICKET_ROOT_ENV = "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT"
EVIDENCE_ROOT_ENV = "CHEM_COMPUTE_EVIDENCE_ROOT"
PROJECT_ROOT_ENV = "CHEM_COMPUTE_PROJECT_ROOT"
_ACTIVE_PROJECT_ROOT: ContextVar[str | None] = ContextVar(
    "chem_authorization_project", default=None
)
_READ_ONLY_ROOTS: ContextVar[bool] = ContextVar("chem_authorization_read_only", default=False)
TICKET_ROOT_POLICY_VERSION = "authorization-ticket-root.v1"
PROJECT_LEASE_VERSION = "chem.compute.project-lease.v1"
# A project lease has no implicit duration. This is only a safety ceiling for
# an explicitly confirmed duration or end time.
PROJECT_LEASE_MAX_TTL_SECONDS = 365 * 24 * 60 * 60
PROJECT_LEASE_DEFAULT_ENGINES = ("vasp", "gaussian", "md", "ml", "structure")
PROJECT_LEASE_DEFAULT_OPERATIONS = (
    "prepare",
    "submit",
    "observe",
    "collect",
    "analyze",
    "rerun",
    "cancel",
)


class AuthorizationTicketRootPolicyError(ValueError):
    def __init__(self, code: str, *, details: JsonDict | None = None) -> None:
        self.code = code
        self.details = dict(details or {})
        super().__init__(code)


@contextmanager
def project_authorization_scope(project_root: str | None, *, read_only: bool = False) -> Iterator[None]:
    """Carry explicit project identity through nested ticket checks without global env changes."""
    token = _ACTIVE_PROJECT_ROOT.set(project_root or _ACTIVE_PROJECT_ROOT.get())
    read_token = _READ_ONLY_ROOTS.set(read_only or _READ_ONLY_ROOTS.get())
    try:
        yield
    finally:
        _ACTIVE_PROJECT_ROOT.reset(token)
        _READ_ONLY_ROOTS.reset(read_token)


def project_authorization_call(handler: Any) -> Any:
    """Keep facade-selected project identity available to nested operation checks."""

    @wraps(handler)
    def scoped(arguments: dict[str, Any]) -> Any:
        with project_authorization_scope(optional_string(arguments.get("project_root"))):
            return handler(arguments)

    return scoped


def authorization_context_schema() -> dict[str, object]:
    return {
        "project_root": {"type": "string"},
        "evidence_root": {"type": "string"},
        "ticket_root": {"type": "string"},
    }


def execution_source_schema() -> dict[str, object]:
    """Shared fields for recording an authorized SSH submission, never executing it."""
    resources = object_schema({
        "nodes": {"type": "integer", "minimum": 1},
        "ntasks": {"type": "integer", "minimum": 1},
        "walltime": {"type": "string"},
        "mem": {"type": "string"},
        "partition": {"type": "string"},
        "exclude_nodes": {"type": "array", "items": {"type": "string"}},
        "whole_node": {"type": "boolean"},
    }, required=["nodes", "ntasks", "walltime"])
    resources["description"] = (
        "Exact scheduler resources used by the SSH command. Values are checked against the existing lease."
    )
    job_receipt = object_schema({
        "status": {"type": "string"},
        "job_id": {"type": "string"},
        "job_ids": {"type": "array", "items": {"type": "string"}},
        "return_code": {"type": "integer"},
        "target": {"type": "string"},
        "workdir": {"type": "string"},
        "resources": resources,
        "stdout_summary": {"type": "string"},
        "stderr_summary": {"type": "string"},
    }, required=["status", "return_code"])
    job_receipt["description"] = (
        "Actual scheduler receipt. For a successful submit include return_code=0 and job_id or job_ids."
    )
    return {
        "execution_source": {
            "type": "string",
            "enum": ["mcp", "ssh_fallback"],
            "description": "Use ssh_fallback only when the command was actually executed directly over SSH.",
        },
        "command_sha256": {
            "type": "string",
            "pattern": "^[a-f0-9]{64}$",
            "description": "SHA-256 of the exact command string supplied to chem_compute_real_run_record.command.",
        },
        "remote_workdir": {
            "type": "string",
            "description": "Exact remote task directory used by the command; it must be inside the lease-bound root.",
        },
        "resources": resources,
        "dry_run": {
            "type": "boolean",
            "description": "Set false only after a real command ran; successful-submit receipts require dry_run=false.",
        },
        "job_receipt": job_receipt,
    }


_AUTHORIZATION_ROOT_ERROR_MESSAGES = {
    "project_root_not_configured": "Chem Compute project root is not configured.",
    "project_root_invalid": "Chem Compute project root is invalid.",
    "project_root_missing": "Chem Compute project root does not exist.",
    "project_root_reparse_forbidden": "Chem Compute project root cannot be a reparse point.",
    "evidence_root_not_configured": "未配置本机证据目录。请设置 CHEM_COMPUTE_EVIDENCE_ROOT; 程序不会在源码仓库创建授权数据。",
    "evidence_root_inside_source_repository": "证据目录位于开发源码仓库内。请使用仓库外的本机目录。",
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
    "project_lease_period_required": "请明确提供项目授权周期或结束时间。",
    "project_lease_ttl_invalid": "Project authorization lease duration must be between 1 second and 365 days.",
    "project_lease_end_invalid": "项目授权结束时间必须是未来的带时区 ISO-8601 时间。",
    "project_lease_invalid": "Project authorization lease is invalid.",
    "project_lease_project_mismatch": "Project authorization lease belongs to a different project.",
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
                if any(
                    optional_string(arguments.get(name)) for name in authorization_context_schema()
                )
                else "environment"
            ),
            "policy_loaded": False,
            **error.details,
        },
    }


def project_lease_schema() -> dict[str, object]:
    return {
        "lease_id": {"type": "string"},
        "project_root": {"type": "string"},
        "target": {"type": "string"},
        "remote_root": {"type": "string"},
        "engines": {"type": "array", "items": {"type": "string"}},
        "resource_budget": {"type": "string"},
        "resource_limits": {
            "type": "object",
            "properties": {
                name: {
                    "type": "number" if name == "max_storage_gb" else "integer",
                    "minimum": minimum,
                }
                for name, minimum in _PROJECT_RESOURCE_MINIMUMS.items()
            },
            "required": list(_PROJECT_RESOURCE_MINIMUMS),
            "additionalProperties": False,
        },
        "runner_profile_refs": {
            "type": "array",
            "minItems": 1,
            "uniqueItems": True,
            "items": {"type": "string", "minLength": 1},
        },
        "max_concurrent_nodes": {"type": "integer", "minimum": 1},
        "walltime_budget": {"type": "string"},
        "allowed_operations": {"type": "array", "items": {"type": "string"}},
        "expected_artifacts": {"type": "array", "items": {"type": "string"}},
        "stop_condition": {"type": "string"},
        "purpose": {"type": "string"},
        "operator": {"type": "string"},
        "ttl_seconds": {
            "type": "integer",
            "minimum": 1,
            "maximum": PROJECT_LEASE_MAX_TTL_SECONDS,
        },
        "project_end_at": {"type": "string"},
        "expires_at": {"type": "string"},
        "lease_path": {"type": "string"},
        "engine": {"type": "string"},
        "operation": {"type": "string"},
        "reason": {"type": "string"},
        **authorization_context_schema(),
    }


def tools() -> list[ToolSpec]:
    from chem_compute_ops.project_authorization_catalog import tools as catalog

    return catalog({
        "authorization_profile": authorization_profile,
        "authorization_create_ticket": authorization_create_ticket,
        "authorization_create_project_lease": authorization_create_project_lease,
        "authorization_check_project_lease": authorization_check_project_lease,
        "authorization_revoke_project_lease": authorization_revoke_project_lease,
        "authorization_check_ticket": authorization_check_ticket,
        "authorization_side_effect_preview": authorization_side_effect_preview,
        "authorization_record_execution": authorization_record_execution,
    })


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
        "project_root": str(resolve_project_root(optional_string(arguments.get("project_root")))),
        "evidence_root": str(configured_authorization_context(arguments)["evidence_root"]),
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


_PROJECT_RESOURCE_MINIMUMS = {
    "max_nodes": 1,
    "max_cpus": 1,
    "max_gpus": 0,
    "max_walltime_minutes": 1,
    "max_storage_gb": 0,
}


def validate_project_execution_limits(arguments: JsonDict) -> JsonDict:
    """Optional explicit caps; never infer GPU, storage or profiles from text."""
    result: JsonDict = {}
    if "resource_limits" in arguments:
        limits = arguments["resource_limits"]
        if not isinstance(limits, dict) or set(limits) != set(_PROJECT_RESOURCE_MINIMUMS):
            raise AuthorizationTicketRootPolicyError("project_execution_limits_invalid")
        for name, minimum in _PROJECT_RESOURCE_MINIMUMS.items():
            number = limits[name]
            types = (int, float) if name == "max_storage_gb" else (int,)
            try:
                valid = type(number) in types and math.isfinite(number) and number >= minimum
            except OverflowError:
                valid = False
            if not valid:
                raise AuthorizationTicketRootPolicyError("project_execution_limits_invalid")
        result["resource_limits"] = dict(limits)
    if "runner_profile_refs" in arguments:
        refs = arguments["runner_profile_refs"]
        if (
            not isinstance(refs, list)
            or not refs
            or any(type(r) is not str or not r.strip() or r != r.strip() or r == "*" for r in refs)
            or len(set(refs)) != len(refs)
        ):
            raise AuthorizationTicketRootPolicyError("project_runner_profiles_invalid")
        result["runner_profile_refs"] = list(refs)
    return result


def authorization_create_project_lease(arguments: JsonDict) -> JsonDict:
    execution_limits = validate_project_execution_limits(arguments)
    context = configured_authorization_context(arguments)
    project_root = context["project_root"] or resolve_project_root()
    root, ticket_root_policy_id = resolve_requested_ticket_root(
        arguments.get("ticket_root"), arguments
    )
    created_at = datetime.now(UTC)
    end_value = optional_string(arguments.get("project_end_at")) or optional_string(
        arguments.get("expires_at")
    )
    ttl_value = arguments.get("ttl_seconds")
    if not end_value and ttl_value is None:
        raise AuthorizationTicketRootPolicyError("project_lease_period_required")
    if end_value:
        try:
            expires_at = parse_timestamp(end_value)
        except (TypeError, ValueError):
            expires_at = None
        if expires_at is None or expires_at.tzinfo is None:
            raise AuthorizationTicketRootPolicyError("project_lease_end_invalid")
        ttl_seconds = int((expires_at - created_at).total_seconds())
    else:
        assert ttl_value is not None
        try:
            ttl_seconds = int(ttl_value)
        except (TypeError, ValueError) as error:
            raise AuthorizationTicketRootPolicyError("project_lease_ttl_invalid") from error
        expires_at = created_at + timedelta(seconds=ttl_seconds)
    if not 1 <= ttl_seconds <= PROJECT_LEASE_MAX_TTL_SECONDS:
        raise AuthorizationTicketRootPolicyError("project_lease_ttl_invalid")
    target = str(arguments["target"]).strip()
    resource_budget = str(arguments["resource_budget"]).strip()
    maximum_project_nodes = arguments.get("max_concurrent_nodes")
    if maximum_project_nodes is not None and (
        type(maximum_project_nodes) is not int or maximum_project_nodes < 1
    ):
        raise AuthorizationTicketRootPolicyError("project_concurrency_budget_invalid")
    walltime_budget = str(arguments["walltime_budget"]).strip()
    if not target or not resource_budget or not walltime_budget:
        raise AuthorizationTicketRootPolicyError("project_lease_invalid")
    engines = [
        str(item).strip().lower()
        for item in arguments.get("engines") or PROJECT_LEASE_DEFAULT_ENGINES
        if str(item).strip()
    ]
    operations = [
        str(item).strip().lower()
        for item in arguments.get("allowed_operations") or PROJECT_LEASE_DEFAULT_OPERATIONS
        if str(item).strip()
    ]
    project_digest = hashlib.sha256(str(project_root).encode("utf-8")).hexdigest()[:10]
    lease_id = optional_string(arguments.get("lease_id")) or (
        f"lease.project.{created_at.strftime('%Y%m%d%H%M%S')}.{project_digest}"
    )
    lease = {
        "schema_version": PROJECT_LEASE_VERSION,
        "authorization_type": "project_lease",
        "authorization_id": lease_id,
        "project_root": str(project_root),
        "target": target,
        "remote_root": optional_string(arguments.get("remote_root")),
        "engines": engines,
        "resource_budget": resource_budget,
        **execution_limits,
        "max_concurrent_nodes": maximum_project_nodes,
        "walltime_budget": walltime_budget,
        "allowed_operations": operations,
        "expected_artifacts": [str(item) for item in arguments.get("expected_artifacts") or []],
        "stop_condition": str(
            arguments.get("stop_condition")
            or "stop on path, ownership, resource, overwrite, delete, cancel, or scheduler-bypass violation"
        ),
        "purpose": str(arguments.get("purpose") or "Project-scoped exploratory computation"),
        "operator": str(
            arguments.get("operator")
            or os.environ.get("USERNAME")
            or os.environ.get("USER")
            or "codex"
        ),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "ttl_seconds": ttl_seconds,
        "project_end_at": expires_at.isoformat().replace("+00:00", "Z"),
        "lease_period_source": "project_end_at" if end_value else "ttl_seconds",
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
        "revoked_at": None,
        "revocation_reason": None,
    }
    root.mkdir(parents=True, exist_ok=True)
    path = assert_confined_ticket_path(
        root / f"{safe_filename(lease_id)}.lease.yaml", approved_root=root
    )
    payload = yaml.safe_dump(lease, allow_unicode=True, sort_keys=False).encode("utf-8")
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix=".lease-", delete=False) as handle:
            temporary_path = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(temporary_path, path, follow_symlinks=False)
    except FileExistsError as error:
        raise AuthorizationTicketRootPolicyError("project_lease_id_already_exists") from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return {
        "status": "ok",
        "lease_id": lease_id,
        "lease_path": str(path),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "lease": lease,
    }


def _resolve_project_lease(arguments: JsonDict) -> tuple[Path, Path, str, JsonDict]:
    approved_root, ticket_root_policy_id = configured_approved_ticket_root(arguments)
    lease_path_value = optional_string(arguments.get("project_lease_path")) or optional_string(
        arguments.get("lease_path")
    )
    if lease_path_value:
        candidate = assert_confined_ticket_path(Path(lease_path_value), approved_root=approved_root)
    else:
        root, _policy_id = resolve_requested_ticket_root(arguments.get("ticket_root"), arguments)
        lease_id = optional_string(arguments.get("lease_id"))
        if not lease_id:
            raise AuthorizationTicketRootPolicyError("project_lease_invalid")
        candidate = assert_confined_ticket_path(
            root / f"{safe_filename(lease_id)}.lease.yaml", approved_root=root
        )
    if not candidate.exists() or not candidate.is_file():
        raise FileNotFoundError(str(candidate))
    lease = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
    if not isinstance(lease, dict) or lease.get("authorization_type") != "project_lease":
        raise AuthorizationTicketRootPolicyError("project_lease_invalid")
    root = assert_confined_ticket_path(
        Path(str(lease.get("ticket_root") or "")),
        approved_root=approved_root,
        require_directory=True,
    )
    if lease.get("ticket_root_policy_id") != ticket_root_policy_id:
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_policy_mismatch")
    if not candidate.is_relative_to(root):
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_binding_mismatch")
    revocation_path = _project_lease_revocation_path(candidate, root=root)
    if revocation_path.exists():
        if revocation_path.is_symlink() or not revocation_path.is_file():
            raise AuthorizationTicketRootPolicyError("project_lease_revocation_record_invalid")
        try:
            revocation = json.loads(revocation_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise AuthorizationTicketRootPolicyError("project_lease_revocation_record_invalid") from error
        if not isinstance(revocation, dict) or revocation.get("lease_id") != lease.get("authorization_id"):
            raise AuthorizationTicketRootPolicyError("project_lease_revocation_record_invalid")
        lease["revoked_at"] = revocation.get("revoked_at")
        lease["revocation_reason"] = revocation.get("reason")
    current_project_root = resolve_project_root(optional_string(arguments.get("project_root")))
    if Path(str(lease.get("project_root") or "")).resolve() != current_project_root:
        raise AuthorizationTicketRootPolicyError("project_lease_project_mismatch")
    return candidate, root, ticket_root_policy_id, lease


def _project_lease_revocation_path(lease_path: Path, *, root: Path) -> Path:
    lease_id = lease_path.name.removesuffix(".lease.yaml")
    return assert_confined_ticket_path(
        root / f"{safe_filename(lease_id)}.revocation.json", approved_root=root
    )


def authorization_check_project_lease(arguments: JsonDict) -> JsonDict:
    path, root, ticket_root_policy_id, lease = _resolve_project_lease(arguments)
    now = datetime.now(UTC)
    expires_at = parse_timestamp(str(lease.get("expires_at") or ""))
    revoked = bool(lease.get("revoked_at"))
    expired = expires_at is None or now > expires_at
    target = optional_string(arguments.get("target"))
    engine = optional_string(arguments.get("engine"))
    operation = optional_string(arguments.get("operation"))
    remote_paths = [
        str(value) for value in arguments.get("remote_paths") or [] if optional_string(value)
    ]
    target_allowed = not target or str(lease.get("target")) in {target, "any", "*"}
    engine_allowed = not engine or engine.lower() in {
        str(item).lower() for item in lease.get("engines") or []
    }
    operation_allowed = not operation or operation.lower() in {
        str(item).lower() for item in lease.get("allowed_operations") or []
    }
    blockers: list[str] = []
    if expired:
        blockers.append("project_lease_expired")
    if revoked:
        blockers.append("project_lease_revoked")
    if not target_allowed:
        blockers.append("project_lease_target_mismatch")
    if not engine_allowed:
        blockers.append("project_lease_engine_not_allowed")
    if not operation_allowed:
        blockers.append("project_lease_operation_not_allowed")
    remote_root = optional_string(lease.get("remote_root"))
    remote_path_allowed = True
    if any(
        not normalize_path_text(value).startswith("/")
        or ".." in PurePosixPath(normalize_path_text(value)).parts
        for value in remote_paths
    ):
        remote_path_allowed = False
        blockers.append("project_lease_remote_path_invalid")
    if remote_paths and remote_root and (
        not normalize_path_text(remote_root).startswith("/")
        or ".." in PurePosixPath(normalize_path_text(remote_root)).parts
    ):
        remote_path_allowed = False
        blockers.append("project_lease_remote_root_invalid")
    if remote_paths and not remote_root:
        remote_path_allowed = False
        blockers.append("project_lease_remote_root_missing")
    elif remote_root:
        remote_path_allowed = all(
            path_in_scope(normalize_path_text(path), normalize_path_text(remote_root))
            for path in remote_paths
        )
        if not remote_path_allowed:
            blockers.append("project_lease_remote_path_out_of_scope")
    resources = arguments.get("resources")
    resource_scope: JsonDict = {"request": {}, "limits": {}, "blockers": []}
    if isinstance(resources, dict):
        resource_scope = evaluate_resource_scope(lease, resources)
        blockers.extend(resource_scope["blockers"])
    expected_artifacts = arguments.get("expected_artifacts")
    artifact_scope = {"request": [], "allowed": lease.get("expected_artifacts") or [], "blockers": []}
    if expected_artifacts is not None:
        if not isinstance(expected_artifacts, list) or any(
            not isinstance(item, str) or not item.strip() for item in expected_artifacts
        ):
            artifact_scope = {
                "request": [],
                "allowed": lease.get("expected_artifacts") or [],
                "blockers": ["authorization_artifact_scope_invalid"],
            }
        else:
            artifact_scope = evaluate_artifact_scope(lease, expected_artifacts)
        blockers.extend(artifact_scope["blockers"])
    return {
        "status": "authorized" if not blockers else "denied",
        "lease_id": lease.get("authorization_id"),
        "lease_path": str(path),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "project_root": lease.get("project_root"),
        "target": lease.get("target"),
        "engines": lease.get("engines") or [],
        "resource_limits": {
            **(lease.get("resource_limits") or {}),
            "max_concurrent_nodes": lease.get("max_concurrent_nodes"),
        },
        "max_concurrent_nodes": lease.get("max_concurrent_nodes"),
        "allowed_operations": lease.get("allowed_operations") or [],
        "expired": expired,
        "revoked": revoked,
        "target_allowed": target_allowed,
        "engine_allowed": engine_allowed,
        "operation_allowed": operation_allowed,
        "remote_root": remote_root,
        "remote_paths": remote_paths,
        "remote_path_allowed": remote_path_allowed,
        "resource_scope": resource_scope,
        "artifact_scope": artifact_scope,
        "blockers": blockers,
    }


def _discover_project_lease_path(arguments: JsonDict) -> Path | None:
    approved_root, _ticket_root_policy_id = configured_approved_ticket_root(arguments)
    search_root, _policy_id = resolve_requested_ticket_root(
        arguments.get("ticket_root"), arguments
    )
    candidates = []
    for candidate in search_root.rglob("*.lease.yaml"):
        try:
            confined = assert_confined_ticket_path(candidate, approved_root=approved_root)
        except (OSError, AuthorizationTicketRootPolicyError):
            continue
        if confined.is_file():
            candidates.append(confined)
    candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    project_root = resolve_project_root(optional_string(arguments.get("project_root")))
    for candidate in candidates:
        try:
            payload = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            continue
        if (
            isinstance(payload, dict)
            and payload.get("authorization_type") == "project_lease"
            and Path(str(payload.get("project_root") or "")).resolve() == project_root
        ):
            return candidate
    return None


def validate_project_lease_scope(
    arguments: JsonDict,
    *,
    target: str | None = None,
    engine: str | None = None,
    operation: str = "prepare",
    remote_paths: list[str] | None = None,
    resources: JsonDict | None = None,
    expected_artifacts: list[str] | None = None,
) -> JsonDict:
    """Validate a project lease without exposing its internal file format to callers."""

    requested_resources = resources if resources is not None else arguments.get("resources")
    if requested_resources is not None and not isinstance(requested_resources, dict):
        return {
            "status": "denied",
            "mode": "project_lease",
            "action": operation,
            "blockers": ["authorization_resource_scope_invalid"],
        }

    lease_path = optional_string(arguments.get("project_lease_path")) or optional_string(
        arguments.get("lease_path")
    )
    if not lease_path and not optional_string(arguments.get("lease_id")):
        try:
            discovered = _discover_project_lease_path(arguments)
        except AuthorizationTicketRootPolicyError as error:
            return {
                "status": "missing",
                "mode": "project_lease",
                "action": operation,
                "blockers": ["project_lease_required", error.code],
            }
        lease_path = str(discovered) if discovered else None
    if not lease_path and not optional_string(arguments.get("lease_id")):
        return {
            "status": "missing",
            "mode": "project_lease",
            "action": operation,
            "blockers": ["project_lease_required"],
        }
    check_arguments = {
        **arguments,
        "lease_path": lease_path,
        "target": target,
        "engine": engine,
        "operation": operation,
        "remote_paths": remote_paths or [],
        "resources": requested_resources,
        "expected_artifacts": expected_artifacts
        if expected_artifacts is not None
        else arguments.get("expected_artifacts"),
    }
    try:
        result = authorization_check_project_lease(check_arguments)
    except FileNotFoundError:
        return {
            "status": "missing",
            "mode": "project_lease",
            "action": operation,
            "lease_path": lease_path,
            "blockers": ["project_lease_path_missing"],
        }
    except AuthorizationTicketRootPolicyError as error:
        return {
            "status": "denied",
            "mode": "project_lease",
            "action": operation,
            "lease_path": lease_path,
            "blockers": [error.code],
        }
    return {
        **result,
        "mode": "project_lease",
        "action": operation,
        # A lease_id-only call resolves the path inside the check; keep it.
        "lease_path": lease_path or result.get("lease_path"),
    }


def record_project_execution(arguments: JsonDict) -> JsonDict:
    from chem_compute_ops.project_authorization_records import record_project_execution as record

    return record(arguments)


def project_operation_ticket_id(
    *,
    lease_id: Any,
    lease_sha256: Any,
    action: Any,
    operation: Any,
    target: Any,
    remote_paths: Any,
    expected_artifacts: Any,
    command_candidates: Any,
    resource_limits: Any=None,
) -> str:
    """Original issuer identity, also used by read-only application projections."""
    descriptor = {
        "lease_id": lease_id,
        "lease_sha256": lease_sha256,
        "action": action,
        "operation": operation,
        "target": target,
        "remote_paths": sorted(str(item) for item in remote_paths),
        "expected_artifacts": sorted(str(item) for item in expected_artifacts),
        "command_candidates": sorted(
            {str(item).strip() for item in command_candidates if str(item).strip()}
        ),
    }
    if resource_limits is not None:
        descriptor["resource_limits"] = resource_limits
    digest = hashlib.sha256(
        json.dumps(descriptor, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:20]
    return f"internal.{safe_filename(str(lease_id or 'project'))}.{digest}"


def project_operation_allowed_commands(*, action: Any, operation: Any, command_candidates: Any) -> list[str]:
    """Preserve the original issuer command vocabulary, including exact descriptors."""
    command_map = {
        "prepare": ["mkdir", "scp", "rsync", "sha256sum", "test"],
        "submit": ["sinfo", "squeue", "mkdir", "scp", "sbatch"],
        "observe": ["squeue", "scontrol", "sacct", "tail", "find"],
        "collect": ["find", "scp", "rsync", "tar", "sha256sum"],
        "analyze": ["find", "gmx", "scp", "sha256sum", "test"],
        "rerun": ["squeue", "mkdir", "scp", "sbatch"],
        "cancel": ["squeue", "scancel"],
    }
    return sorted(set([*command_map.get(operation, []), action, *command_candidates]))


def issue_project_operation_ticket(
    arguments: JsonDict,
    *,
    action: str,
    engine: str,
    operation: str,
    target: str | None = None,
    remote_paths: list[str] | None = None,
    expected_artifacts: list[str] | None = None,
    command_candidates: list[str] | None = None,
) -> JsonDict:
    """Derive an internal ticket from a valid project lease.

    Agents and users work with the project lease.  Engine adapters still use
    their existing ticket-shaped contract, so this bridge creates a stable,
    project-scoped file without exposing ticket fields as a user workflow.
    """

    checked = validate_project_lease_scope(
        arguments,
        target=target,
        engine=engine,
        operation=operation,
        remote_paths=remote_paths,
    )
    if checked.get("status") != "authorized":
        return {
            **checked,
            "mode": "project_lease_internal_ticket",
            "action": action,
            "ticket_path": None,
        }
    lease_path = Path(str(checked["lease_path"]))
    lease = yaml.safe_load(lease_path.read_text(encoding="utf-8")) or {}
    if not isinstance(lease, dict):
        return {
            **checked,
            "mode": "project_lease_internal_ticket",
            "action": action,
            "status": "denied",
            "blockers": ["project_lease_invalid"],
            "ticket_path": None,
        }
    ticket_root = lease_path.parent
    artifacts = [str(item) for item in expected_artifacts or []]
    exact_commands = sorted(
        {str(item).strip() for item in command_candidates or [] if str(item).strip()}
    )
    resource_limits = (
        lease.get("resource_limits")
        if engine == "vasp" and operation in {"submit", "rerun"}
        else None
    )
    lease_sha256 = hashlib.sha256(lease_path.read_bytes()).hexdigest()
    ticket_id = project_operation_ticket_id(
        lease_id=lease.get("authorization_id"),
        lease_sha256=lease_sha256,
        action=action,
        operation=operation,
        target=target or lease.get("target"),
        remote_paths=remote_paths or [],
        expected_artifacts=artifacts,
        command_candidates=exact_commands,
        resource_limits=resource_limits,
    )
    ticket_path = assert_confined_ticket_path(
        ticket_root / f"{ticket_id}.yaml", approved_root=ticket_root
    )
    if not ticket_path.exists():
        now = datetime.now(UTC)
        ticket = {
            "schema_version": "chem.compute.internal-operation-ticket.v1",
            "status": "authorized",
            "authorization_id": ticket_id,
            "project_lease_id": lease.get("authorization_id"),
            "project_lease_path": str(lease_path),
            "project_lease_sha256": lease_sha256,
            "engine": engine,
            "operation": operation,
            "project_root": lease.get("project_root"),
            "purpose": f"Internal {operation} action derived from project lease",
            "operator": lease.get("operator") or "codex",
            "target": target or lease.get("target"),
            "resource_budget": lease.get("resource_budget"),
            "resource_limits": lease.get("resource_limits"),
            "max_concurrent_nodes": lease.get("max_concurrent_nodes"),
            "walltime_budget": lease.get("walltime_budget"),
            "allowed_commands": project_operation_allowed_commands(
                action=action, operation=operation, command_candidates=exact_commands
            ),
            "allowed_actions": [action, operation],
            "expected_artifacts": artifacts,
            "remote_paths": sorted(str(item) for item in remote_paths or []),
            "stop_condition": lease.get("stop_condition"),
            "ticket_root": str(ticket_root),
            "ticket_root_policy_id": lease.get("ticket_root_policy_id"),
            "created_at": now.isoformat().replace("+00:00", "Z"),
            "expires_at": lease.get("expires_at"),
        }
        ticket_path.write_text(
            yaml.safe_dump(ticket, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )
    return {
        **checked,
        "status": "authorized",
        "mode": "project_lease_internal_ticket",
        "action": action,
        "ticket_id": ticket_id,
        "ticket_path": str(ticket_path),
        "project_lease_id": lease.get("authorization_id"),
    }


def authorization_revoke_project_lease(arguments: JsonDict) -> JsonDict:
    path, root, ticket_root_policy_id, lease = _resolve_project_lease(arguments)
    if lease.get("revoked_at"):
        return {
            "status": "ok",
            "lease_id": lease.get("authorization_id"),
            "already_revoked": True,
            "lease_path": str(path),
        }
    revoked_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    revocation_path = _project_lease_revocation_path(path, root=root)
    revocation = {
        "schema_version": "chem.compute.project-lease-revocation.v1",
        "lease_id": lease.get("authorization_id"),
        "revoked_at": revoked_at,
        "reason": str(arguments["reason"]),
    }
    payload = json.dumps(revocation, ensure_ascii=False, sort_keys=True) + "\n"
    temporary_path: Path | None = None
    try:
        if revocation_path.exists() or revocation_path.is_symlink():
            if revocation_path.is_symlink() or not revocation_path.is_file():
                raise AuthorizationTicketRootPolicyError("project_lease_revocation_record_invalid")
            return {
                "status": "ok",
                "lease_id": lease.get("authorization_id"),
                "already_revoked": True,
                "lease_path": str(path),
            }
        with tempfile.NamedTemporaryFile(dir=root, prefix=".revocation-", delete=False) as handle:
            temporary_path = Path(handle.name)
            handle.write(payload.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        os.link(temporary_path, revocation_path, follow_symlinks=False)
    except FileExistsError:
        return {
            "status": "ok",
            "lease_id": lease.get("authorization_id"),
            "already_revoked": True,
            "lease_path": str(path),
        }
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return {
        "status": "ok",
        "lease_id": lease.get("authorization_id"),
        "lease_path": str(path),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "revoked_at": revoked_at,
        "revocation_path": str(revocation_path),
    }


def authorization_check_ticket(arguments: JsonDict) -> JsonDict:
    # A ticket is bound to the project/evidence roots recorded at creation.
    # Reuse that binding for every lifecycle operation; otherwise checking the
    # ticket from a different current project can incorrectly report it out of
    # scope before the ticket itself is read.
    path, root, ticket_root_policy_id, ticket = resolve_bound_ticket(
        arguments,
        use_ticket_context_fallback=True,
    )
    return evaluate_authorization_ticket(
        path=path,
        root=root,
        ticket_root_policy_id=ticket_root_policy_id,
        ticket=ticket,
        command=str(arguments.get("command") or ""),
        target=optional_string(arguments.get("target")),
    )


def evaluate_authorization_ticket(
    *,
    path: Path,
    root: Path,
    ticket_root_policy_id: str,
    ticket: JsonDict,
    command: str,
    target: str | None,
) -> JsonDict:
    now = datetime.now(UTC)
    expires_at = parse_timestamp(str(ticket.get("expires_at", "")))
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
    require_remote_namespace: bool = False,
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
    if require_remote_namespace and not requested_paths:
        blockers.append("authorization_remote_namespace_required")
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
    from chem_compute_ops.project_authorization_records import (
        authorization_record_execution as record,
    )

    return record(arguments)


def resolve_ticket(arguments: JsonDict) -> Path:
    path, _root, _ticket_root_policy_id, _ticket = resolve_bound_ticket(arguments)
    return path


def resolve_ticket_with_policy(arguments: JsonDict) -> tuple[Path, Path, str]:
    path, root, ticket_root_policy_id, _ticket = resolve_bound_ticket(arguments)
    return path, root, ticket_root_policy_id


def resolve_bound_ticket(
    arguments: JsonDict,
    *,
    use_ticket_context_fallback: bool = False,
) -> tuple[Path, Path, str, JsonDict]:
    if path := optional_string(arguments.get("ticket_path")):
        # An explicit file carries its own ticket-root binding. Use that
        # directory as request context, then validate it against the configured
        # external evidence root instead of re-bucketing it by cwd.
        path_context = dict(arguments)
        path_context.setdefault("ticket_root", str(Path(path).resolve().parent))
        candidate_path = Path(path)
        try:
            approved_root, ticket_root_policy_id = configured_approved_ticket_root(path_context)
            candidate = assert_confined_ticket_path(candidate_path, approved_root=approved_root)
        except AuthorizationTicketRootPolicyError:
            if (
                not use_ticket_context_fallback
                or not candidate_path.is_absolute()
                or ".." in candidate_path.parts
                or candidate_path.is_symlink()
                or not candidate_path.is_file()
            ):
                raise
            try:
                raw_ticket = yaml.safe_load(candidate_path.read_text(encoding="utf-8")) or {}
            except (OSError, yaml.YAMLError) as exc:
                raise AuthorizationTicketRootPolicyError(
                    "authorization_ticket_path_out_of_scope"
                ) from exc
            if not isinstance(raw_ticket, dict):
                raise AuthorizationTicketRootPolicyError("authorization_ticket_invalid") from None
            fallback_context = dict(arguments)
            for name in ("project_root", "evidence_root"):
                if not optional_string(fallback_context.get(name)) and optional_string(
                    raw_ticket.get(name)
                ):
                    fallback_context[name] = raw_ticket[name]
            approved_root, ticket_root_policy_id = configured_approved_ticket_root(fallback_context)
            candidate = assert_confined_ticket_path(candidate_path, approved_root=approved_root)
    else:
        approved_root, ticket_root_policy_id = configured_approved_ticket_root(arguments)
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
    if ticket.get("project_lease_id"):
        parent_path = Path(
            str(
                ticket.get("project_lease_path")
                or root / f"{safe_filename(str(ticket['project_lease_id']))}.lease.yaml"
            )
        )
        try:
            parent_path = assert_confined_ticket_path(parent_path, approved_root=root)
            parent = authorization_check_project_lease(
                {
                    **{k: arguments[k] for k in authorization_context_schema() if k in arguments},
                    "lease_path": str(parent_path),
                    "project_root": ticket.get("project_root"),
                    "target": ticket.get("target"),
                    "engine": ticket.get("engine"),
                    "operation": ticket.get("operation"),
                    "remote_paths": ticket.get("remote_paths") or [],
                }
            )
            if (
                parent.get("status") != "authorized"
                or parent.get("lease_id") != ticket["project_lease_id"]
            ):
                raise AuthorizationTicketRootPolicyError("project_lease_parent_invalid")
            if (
                ticket.get("project_lease_sha256")
                and hashlib.sha256(parent_path.read_bytes()).hexdigest()
                != ticket["project_lease_sha256"]
            ):
                raise AuthorizationTicketRootPolicyError("project_lease_parent_changed")
        except (OSError, yaml.YAMLError) as exc:
            raise AuthorizationTicketRootPolicyError("project_lease_parent_unavailable") from exc
    return candidate, root, ticket_root_policy_id, ticket


def read_current_project_operation_ticket(context: JsonDict, ticket_path: str) -> Any:
    """Read a current internal ticket/parent pair without creating authority roots.

    Byte snapshots detect changes observed during projection, not an atomic
    transaction with a later operation. No authority is derived from history.
    """
    with project_authorization_scope(context.get("project_root"), read_only=True):
        path, root, _policy, ticket = resolve_bound_ticket({**context, "ticket_path": ticket_path})
        ticket_bytes = path.read_bytes()
        if json.dumps(yaml.safe_load(ticket_bytes), sort_keys=True, allow_nan=False) != json.dumps(
            ticket, sort_keys=True, allow_nan=False
        ):
            raise ValueError("internal ticket changed during read")
        lease_path, _root, _policy, lease = _resolve_project_lease(
            {
                **context,
                "ticket_root": str(root),
                "lease_path": ticket.get("project_lease_path"),
            }
        )
        lease_bytes = lease_path.read_bytes()
        if json.dumps(yaml.safe_load(lease_bytes), sort_keys=True, allow_nan=False) != json.dumps(
            lease, sort_keys=True, allow_nan=False
        ):
            raise ValueError("project lease changed during read")
        if hashlib.sha256(lease_bytes).hexdigest() != ticket.get("project_lease_sha256"):
            raise ValueError("current project lease differs from original internal ticket")
        return ticket, lease, lease_path, (ticket_bytes, lease_bytes)


def validate_project_operation_projection(
    ticket: JsonDict,
    lease: JsonDict,
    *,
    project_root: str,
    action: str,
    operation: str,
    engine: str,
) -> JsonDict:
    """Shared current-parent checks for narrow application permission projections."""
    scope = validate_project_execution_limits(lease)
    if set(scope) != {"resource_limits", "runner_profile_refs"}:
        raise ValueError("explicit project resource and runner limits required")
    now = datetime.now(UTC)
    for record in (lease, ticket):
        created = parse_timestamp(str(record.get("created_at") or ""))
        expires = parse_timestamp(str(record.get("expires_at") or ""))
        if (
            created is None
            or expires is None
            or created.tzinfo is None
            or expires.tzinfo is None
            or not created <= now < expires
        ):
            raise ValueError("current authorization timestamps invalid")
    if (
        lease.get("schema_version") != PROJECT_LEASE_VERSION
        or ticket.get("schema_version") != "chem.compute.internal-operation-ticket.v1"
        or ticket.get("status") != "authorized"
        or ticket.get("revoked_at")
        or ticket.get("engine") != engine
        or ticket.get("operation") != operation
        or ticket.get("allowed_actions") != [action, operation]
        or ticket.get("project_lease_id") != lease.get("authorization_id")
        or ticket.get("project_root") != str(resolve_project_root(project_root))
        or not isinstance(lease.get("stop_condition"), str)
        or not lease["stop_condition"].strip()
    ):
        raise ValueError("internal operation authority identity or scope invalid")
    # JSON preserves numeric/boolean distinctions that Python equality loses.
    for name in (
        "resource_budget",
        "resource_limits",
        "max_concurrent_nodes",
        "walltime_budget",
        "stop_condition",
        "operator",
        "expires_at",
    ):
        if json.dumps(ticket.get(name), sort_keys=True, allow_nan=False) != json.dumps(
            lease.get(name), sort_keys=True, allow_nan=False
        ):
            raise ValueError("internal authority differs from current parent: " + name)
    return scope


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


def configured_authorization_context(
    arguments: JsonDict | None = None, *, create_directories: bool = True
) -> JsonDict:
    """Resolve scoped paths; internal read-only probes may skip directory creation.

    Missing scoped children in that mode are paths only, never an authority.
    The configured evidence base must still exist and satisfy the same policy.
    """
    arguments = arguments or {}
    create_directories = create_directories and not _READ_ONLY_ROOTS.get()
    request_context = any(
        optional_string(arguments.get(name)) for name in authorization_context_schema()
    )
    project_root_value = (
        optional_string(arguments.get("project_root")) or _ACTIVE_PROJECT_ROOT.get()
    )
    project_root = resolve_project_root(
        project_root_value or optional_string(os.environ.get(PROJECT_ROOT_ENV)) or str(Path.cwd())
    )
    evidence_argument = optional_string(arguments.get("evidence_root"))
    evidence_root_value = evidence_argument or optional_string(os.environ.get(EVIDENCE_ROOT_ENV))
    if not evidence_root_value:
        raise AuthorizationTicketRootPolicyError("evidence_root_not_configured")
    evidence_root = Path(evidence_root_value)
    if not evidence_root.is_absolute() or ".." in evidence_root.parts:
        raise AuthorizationTicketRootPolicyError("evidence_root_invalid")
    if path_is_reparse_point(evidence_root):
        raise AuthorizationTicketRootPolicyError("evidence_root_reparse_forbidden")
    evidence_root = evidence_root.resolve(strict=False)
    if evidence_root.is_relative_to(PROJECT_ROOT.resolve()):
        raise AuthorizationTicketRootPolicyError("evidence_root_inside_source_repository")
    if not evidence_root.exists() and create_directories:
        try:
            evidence_root.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise AuthorizationTicketRootPolicyError(
                "evidence_root_unavailable", details={"os_error": type(error).__name__}
            ) from error
    if not evidence_root.exists() or not evidence_root.is_dir():
        raise AuthorizationTicketRootPolicyError("evidence_root_missing")
    configured_root = optional_string(arguments.get("ticket_root"))
    if configured_root is None and not project_root_value and evidence_argument is None:
        configured_root = optional_string(os.environ.get(AUTHORIZATION_TICKET_ROOT_ENV))
    # A machine-wide evidence location is only a base, never a shared project
    # authority. Keep an already scoped path stable so a lease can be reused
    # when the caller supplies its exact evidence directory.
    project_id = hashlib.sha256(os.path.normcase(str(project_root)).encode("utf-8")).hexdigest()[
        :16
    ]
    already_scoped = evidence_root.name == project_id and evidence_root.parent.name == "projects"
    if configured_root is None and not already_scoped:
        scoped_evidence = evidence_root / "projects" / project_id
        assert_no_reparse_path(evidence_root, scoped_evidence)
        evidence_root = scoped_evidence
        if create_directories:
            try:
                evidence_root.mkdir(parents=True, exist_ok=True)
            except OSError as error:
                raise AuthorizationTicketRootPolicyError(
                    "evidence_root_unavailable", details={"os_error": type(error).__name__}
                ) from error
    root = Path(configured_root) if configured_root else evidence_root / "authorization_tickets"
    if not root.is_absolute() or ".." in root.parts:
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_invalid")
    if not create_directories:
        assert_no_reparse_path(evidence_root, root)
    resolved = root.resolve()
    if not resolved.is_relative_to(evidence_root):
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_outside_evidence_root")
    if create_directories and not resolved.exists() and (not configured_root or request_context):
        try:
            resolved.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise AuthorizationTicketRootPolicyError(
                "authorization_ticket_root_unavailable",
                details={"os_error": type(error).__name__},
            ) from error
    if (create_directories and not resolved.exists()) or (
        resolved.exists() and not resolved.is_dir()
    ):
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
    configured = (
        configured_value
        or _ACTIVE_PROJECT_ROOT.get()
        or optional_string(os.environ.get(PROJECT_ROOT_ENV))
    )
    if configured:
        project_root = Path(configured)
    elif PROJECT_ROOT_ENV in os.environ:
        raise AuthorizationTicketRootPolicyError("project_root_not_configured")
    else:
        project_root = Path.cwd()
    if not project_root.is_absolute() or ".." in project_root.parts:
        raise AuthorizationTicketRootPolicyError("project_root_invalid")
    try:
        resolved = project_root.resolve(strict=True)
    except FileNotFoundError as error:
        raise AuthorizationTicketRootPolicyError("project_root_missing") from error
    if not resolved.is_dir():
        raise AuthorizationTicketRootPolicyError("project_root_invalid")
    assert_outside_runtime_roots(resolved)
    if path_is_reparse_point(resolved):
        raise AuthorizationTicketRootPolicyError("project_root_reparse_forbidden")
    return resolved


def assert_outside_runtime_roots(path: Path) -> None:
    """Apply the existing source/install exclusions to a specific local target.

    Project/evidence roots may be ancestors of a runtime tree. Check each
    concrete target as well, including paths that do not yet exist.
    """
    forbidden_roots = [PROJECT_ROOT, Path(__file__).resolve().parents[4]]
    for name in ("CHEM_COMPUTE_REPO_ROOT", "CHEM_COMPUTE_INSTALL_ROOT"):
        if value := optional_string(os.environ.get(name)):
            forbidden_roots.append(Path(value).expanduser().resolve())
    if any(path.resolve().is_relative_to(root.resolve()) for root in forbidden_roots):
        raise AuthorizationTicketRootPolicyError("project_root_not_configured")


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
    canonical_approved_root = approved_root.resolve(strict=False)
    canonical_path = lexical_path.resolve(strict=False)
    # macOS exposes /var as a symlink to /private/var. Compare canonical paths
    # so a request and its configured root can use either spelling, while the
    # reparse-point walk below still rejects user-controlled links.
    if not canonical_path.is_relative_to(canonical_approved_root):
        raise AuthorizationTicketRootPolicyError("authorization_ticket_path_out_of_scope")
    assert_no_reparse_path(canonical_approved_root, lexical_path)
    resolved = canonical_path
    if require_directory and resolved.exists() and not resolved.is_dir():
        raise AuthorizationTicketRootPolicyError("authorization_ticket_root_not_directory")
    return resolved


def assert_no_reparse_path(approved_root: Path, path: Path) -> None:
    canonical_approved_root = approved_root.resolve(strict=False)
    canonical_path = path.resolve(strict=False)
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current /= part
        if not path_is_reparse_point(current):
            continue
        resolved_current = current.resolve(strict=False)
        # Permit only a system-level spelling alias such as /var -> /private/var
        # that resolves to an ancestor of the approved root. A reparse point at
        # or below the approved root remains forbidden even when it points back
        # inside the approved tree.
        is_ancestor_alias = (
            resolved_current != canonical_approved_root
            and not current.parent.resolve(strict=False).is_relative_to(canonical_approved_root)
            and canonical_approved_root.is_relative_to(resolved_current)
            and canonical_path.is_relative_to(resolved_current)
            and not resolved_current.is_relative_to(canonical_approved_root)
        )
        if is_ancestor_alias:
            continue
        if current == approved_root:
            raise AuthorizationTicketRootPolicyError("authorization_ticket_root_reparse_forbidden")
        raise AuthorizationTicketRootPolicyError("authorization_ticket_path_reparse_forbidden")


def path_is_reparse_point(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        attributes = getattr(path.lstat(), "st_file_attributes", 0)
    except FileNotFoundError:
        return False
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


































def append_compute_registry(record: JsonDict) -> None:
    authority = Path(record["ticket_path"]).stem if record.get("ticket_path") else record["lease_id"]
    source = "SSH fallback" if record.get("execution_source") == "ssh_fallback" else "MCP"
    line = (
        f"| {record['run_id']} | {authority} | mcp.authorization | "
        f"| {record['command']} | {record['recorded_at']} | {record['recorded_at']} | "
        f"{record['status']} | {','.join(record['artifact_ids'])} | {source} execution |\n"
    )
    registry_path = compute_run_registry_path(Path(record["ticket_root"]))
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    with registry_path.open("a", encoding="utf-8") as handle:
        handle.write(line)
