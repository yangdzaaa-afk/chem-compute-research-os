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
    "research_decision_package_version",
    "research_decision_package_sha256",
    "method_decision_ref",
    "method_decision_version",
    "method_decision_sha256",
    "modeling_decision_ref",
    "modeling_decision_version",
    "modeling_decision_sha256",
    "parameter_decision_set_refs",
    "parameter_decision_set_versions",
    "parameter_decision_set_sha256",
    "task_center_admission_ref",
    "state_center_snapshot_ref",
    "state_center_snapshot_sha256",
)

DECISION_AUTHORITY_FIELDS = (
    ("research_decision_package_ref", "research_decision_package_version", "research_decision_package_sha256"),
    ("method_decision_ref", "method_decision_version", "method_decision_sha256"),
    ("modeling_decision_ref", "modeling_decision_version", "modeling_decision_sha256"),
)

_AUTHORITY_RESOLVER: object | None = None
_TASK_AUTHORITY_RESOLVER: object | None = None


def configure_decision_authority_resolver(resolver: object | None) -> None:
    """Install the process-local resolver used by execution gates.

    The router owns the gate, while the durable store and typed decision models
    remain owned by ``chem_compute_ops``. Tests can inject an isolated resolver;
    production entrypoints may configure one from their evidence root.
    """

    global _AUTHORITY_RESOLVER
    _AUTHORITY_RESOLVER = resolver


def configured_decision_authority_resolver() -> object | None:
    return _AUTHORITY_RESOLVER


def configure_task_authority_resolver(resolver: object | None) -> None:
    """Install the TaskCenter/StateCenter reader backed by the same store."""
    global _TASK_AUTHORITY_RESOLVER
    _TASK_AUTHORITY_RESOLVER = resolver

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
        # Engine-specific execution and input-materialization entrypoints do
        # not all contain a scheduler verb, so keep them explicit here.
        "md_engine_gromacs_remote_smoke",
        "md_engine_lammps_remote_smoke",
        "md_engine_cp2k_remote_smoke",
        "mlip_score_structure",
        "mlip_relax_short",
        "mlip_prepare_batch_manifest",
        "mlip_submit_batch",
        "mlip_collect_batch_results",
        "ml_train_create_run_manifest",
        "vasp_input_bundle_compile",
        "vasp_materialize_input_bundle",
        "gaussian_render_input",
        "gaussian_render_gjf",
        "gaussian_submit_ready_task",
        "gaussian_submit_ready_batch",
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
    "profile",
    "select",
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
        elif field in {
            "research_decision_package_version",
            "method_decision_version",
            "modeling_decision_version",
        }:
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                invalid.append(field)
        elif field == "parameter_decision_set_versions":
            if (
                not isinstance(value, list)
                or not value
                or not all(isinstance(item, int) and not isinstance(item, bool) and item >= 1 for item in value)
            ):
                invalid.append(field)
        elif field == "parameter_decision_set_sha256":
            if (
                not isinstance(value, list)
                or not value
                or not all(isinstance(item, str) and _SHA256_RE.fullmatch(item.strip()) for item in value)
            ):
                invalid.append(field)
        elif field == "state_center_snapshot_sha256":
            if not isinstance(value, str) or not _SHA256_RE.fullmatch(value.strip()):
                invalid.append(field)
        elif not isinstance(value, str) or not value.strip():
            invalid.append(field)
    return missing, invalid


def readback_decision_authority(context: object) -> JsonDict:
    """Resolve all four decisions from durable authority before execution.

    The function deliberately returns a small receipt instead of exposing
    typed decision objects to handlers. Missing resolver configuration and any
    malformed, revoked, stale, or hash-mismatched record fail closed.
    """

    missing, invalid = validate_decision_context(context)
    if missing or invalid:
        return {
            "ok": False,
            "code": "decision_authority_required",
            "missing_fields": missing,
            "invalid_fields": invalid,
            "authority_readback_performed": False,
        }
    if not isinstance(context, dict):
        return {"ok": False, "code": "decision_authority_unresolved"}
    resolver = configured_decision_authority_resolver()
    if resolver is None:
        return {
            "ok": False,
            "code": "decision_authority_unresolved",
            "reason": "persistent resolver is not configured",
            "authority_readback_performed": False,
        }
    task_resolver = _TASK_AUTHORITY_RESOLVER
    if task_resolver is not None and hasattr(task_resolver, "resolve_execution_context"):
        try:
            receipt = task_resolver.resolve_execution_context(context)
        except Exception as exc:
            return {
                "ok": False,
                "code": "decision_authority_unresolved",
                "reason": type(exc).__name__,
                "authority_readback_performed": True,
            }
        return {
            "ok": True,
            "authority_readback_performed": True,
            **receipt,
        }
    try:
        from chem_compute_campaign.research_decision import (
            MethodDecisionModel,
            ModelingDecisionModel,
            ParameterDecisionSetModel,
            ResearchDecisionPackageModel,
        )

        specs = (
            ("research_decision_package", "research_decision_package_ref", ResearchDecisionPackageModel),
            ("method_decision", "method_decision_ref", MethodDecisionModel),
            ("modeling_decision", "modeling_decision_ref", ModelingDecisionModel),
        )
        receipts: list[dict[str, object]] = []
        for kind, ref_field, model_type in specs:
            ref = str(context[ref_field]).strip()
            version = context.get(ref_field.replace("_ref", "_version"))
            digest = context.get(ref_field.replace("_ref", "_sha256"))
            if not isinstance(version, int) or version < 1 or not isinstance(digest, str):
                return {"ok": False, "code": "decision_authority_required", "missing_fields": [ref_field.replace("_ref", "_version"), ref_field.replace("_ref", "_sha256")], "authority_readback_performed": False}
            _, model, _ = resolver.resolve(decision_kind=kind, decision_ref=ref, version=version, expected_content_sha256=digest, model_type=model_type)
            _validate_cross_references(kind, model, context)
            receipts.append({"decision_kind": kind, "decision_ref": ref, "version": version})
        refs = context["parameter_decision_set_refs"]
        versions = context.get("parameter_decision_set_versions")
        digests = context.get("parameter_decision_set_sha256")
        if not isinstance(versions, list) or not isinstance(digests, list) or len(refs) != len(versions) or len(refs) != len(digests):
            return {"ok": False, "code": "decision_authority_required", "missing_fields": ["parameter_decision_set_versions", "parameter_decision_set_sha256"], "authority_readback_performed": False}
        for ref, version, digest in zip(refs, versions, digests, strict=True):
            if not isinstance(version, int) or version < 1 or not isinstance(digest, str):
                return {"ok": False, "code": "decision_authority_required", "invalid_fields": ["parameter_decision_set_versions", "parameter_decision_set_sha256"], "authority_readback_performed": False}
            _, model, _ = resolver.resolve(decision_kind="parameter_decision_set", decision_ref=ref, version=version, expected_content_sha256=digest, model_type=ParameterDecisionSetModel)
            _validate_cross_references("parameter_decision_set", model, context)
            receipts.append({"decision_kind": "parameter_decision_set", "decision_ref": ref, "version": version})
    except Exception as exc:
        return {"ok": False, "code": "decision_authority_unresolved", "reason": type(exc).__name__, "authority_readback_performed": True}
    return {"ok": True, "authority_readback_performed": True, "decisions": receipts}


def _validate_cross_references(kind: str, model: object, context: dict[str, Any]) -> None:
    """Reject a durable decision whose embedded refs disagree with the call."""

    checks = {
        "research_decision_package": ("research_decision_package_ref",),
        "method_decision": ("method_decision_ref",),
        "modeling_decision": ("modeling_decision_ref",),
        "parameter_decision_set": (),
    }
    for field in checks[kind]:
        value = getattr(model, field, None)
        if value is not None and value != context[field]:
            raise ValueError(f"{kind} cross-reference mismatch")
    for field in ("method_decision_ref", "modeling_decision_ref"):
        value = getattr(model, field, None)
        if value is not None and value != context[field]:
            raise ValueError(f"{kind} cross-reference mismatch")


def authority_error(context: object, *, require_readback: bool = False) -> JsonDict | None:
    readback = readback_decision_authority(context) if require_readback else None
    missing, invalid = validate_decision_context(context)
    if require_readback and (readback is None or not readback.get("ok")):
        return {
            "contract_version": "chem.mcp.error.v1",
            "code": str((readback or {}).get("code") or "decision_authority_unresolved"),
            "message": "Execution authority could not be resolved from the persistent decision store.",
            "retryable": False,
            "details": {
                **dict(readback or {}),
                "scientific_success_claim": False,
            },
            "expected_fields": list(DECISION_CONTEXT_FIELDS),
        }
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
