"""Fail-closed authority references for execution-facing MCP calls.

The router cannot prove scientific validity from a reference alone.  It can,
however, require callers to bind execution to the persisted decision and state
records before a mutating handler is reached.
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

JsonDict = dict[str, Any]

DECISION_CONTEXT_FIELDS = (
    "research_decision_package_ref",
    "method_decision_ref",
    "modeling_decision_ref",
    "parameter_decision_set_refs",
    "task_center_admission_ref",
    "state_center_snapshot_ref",
    "state_center_snapshot_sha256",
)

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_ACTIVE_DECISION_CONTEXT: ContextVar[object | None] = ContextVar(
    "chem_compute_active_decision_context", default=None
)
_INTERNAL_EXECUTION_SCOPE: ContextVar[bool] = ContextVar(
    "chem_compute_internal_execution_scope", default=False
)

_EXECUTION_TOOL_NAMES = frozenset(
    {
        "chem_compute_real_run_submit",
        "chem_compute_real_run_collect",
        "chem_compute_real_run_cancel",
        "chem_compute_real_run_record",
    }
)
_EXECUTION_MARKERS = (
    "submit",
    "stage",
    "materialize",
    "collect",
    "transfer",
    "cancel",
    "cleanup",
    "train",
    "restart",
    "run_command",
    "run_shell",
    "run_tool",
    "run_python_env",
)
_READ_ONLY_MARKERS = (
    "status",
    "snapshot",
    "progress",
    "detail",
    "targets",
    "queue",
    "nodes",
    "probe",
    "parse",
    "qualif",
    "validate",
    "audit",
    "read",
    "list",
    "query",
    "discover",
    "plan",
    "preview",
)


def execution_authority_required(
    *, server: str, tool: str, arguments: JsonDict | None = None
) -> bool:
    """Return whether a call must carry the persisted authority references."""

    canonical_server = server.strip().lower()
    canonical_tool = tool.strip().lower()
    if canonical_tool in _EXECUTION_TOOL_NAMES:
        return True
    if canonical_server in {"authorization", "design-kb", "legacy-reuse"}:
        return False
    if any(marker in canonical_tool for marker in _READ_ONLY_MARKERS):
        return False
    if any(marker in canonical_tool for marker in _EXECUTION_MARKERS):
        return True
    # A generic command wrapper is execution-facing even when its command is
    # supplied by a caller; the target handler still applies its own policy.
    if canonical_tool in {"remote_run_command", "remote_run_shell"}:
        return True
    _ = arguments
    return False


def validate_decision_context(context: object) -> tuple[list[str], list[str]]:
    """Return (missing, invalid) without reading or writing an authority store."""

    if not isinstance(context, dict):
        return list(DECISION_CONTEXT_FIELDS), []
    missing: list[str] = []
    invalid: list[str] = []
    for field in DECISION_CONTEXT_FIELDS:
        if field not in context or context[field] in (None, "", []):
            missing.append(field)
            continue
        value = context[field]
        if field == "parameter_decision_set_refs":
            if (
                not isinstance(value, list)
                or not value
                or not all(isinstance(item, str) and item.strip() for item in value)
            ):
                invalid.append(field)
        elif field == "state_center_snapshot_sha256":
            if not isinstance(value, str) or not _SHA256_RE.fullmatch(value.strip()):
                invalid.append(field)
        elif not isinstance(value, str) or not value.strip():
            invalid.append(field)
    return missing, invalid


def authority_error(context: object) -> JsonDict | None:
    missing, invalid = validate_decision_context(context)
    if not missing and not invalid:
        return None
    return {
        "contract_version": "chem.mcp.error.v1",
        "code": "decision_authority_required",
        "message": (
            "Execution-facing MCP calls require persisted ResearchDecisionPackage, "
            "MethodDecision, ModelingDecision, ParameterDecisionSet, TaskCenter, "
            "and StateCenter references before the handler can run."
        ),
        "retryable": False,
        "details": {
            "missing_fields": missing,
            "invalid_fields": invalid,
            "authority_readback_performed": False,
            "scientific_success_claim": False,
        },
        "expected_fields": list(DECISION_CONTEXT_FIELDS),
    }


def active_decision_context() -> object | None:
    return _ACTIVE_DECISION_CONTEXT.get()


def internal_execution_scope_active() -> bool:
    return _INTERNAL_EXECUTION_SCOPE.get()


@contextmanager
def decision_authority_scope(context: object):
    token = _ACTIVE_DECISION_CONTEXT.set(context)
    try:
        yield
    finally:
        _ACTIVE_DECISION_CONTEXT.reset(token)


@contextmanager
def internal_execution_scope():
    token = _INTERNAL_EXECUTION_SCOPE.set(True)
    try:
        yield
    finally:
        _INTERNAL_EXECUTION_SCOPE.reset(token)
