"""Fail-closed authority references for execution-facing MCP calls.

The router cannot prove scientific validity from a reference alone.  It can,
however, require callers to bind execution to the persisted decision and state
records before a mutating handler is reached.
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from typing import Any

from chem_compute_core.execution_mode import (
    ExecutionMode,
    configured_execution_mode,
    normalize_execution_mode,
)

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
    "task_graph_ref",
    "task_node_ref",
    "task_center_admission_ref",
    "state_center_snapshot_ref",
    "state_center_snapshot_sha256",
)

DECISION_AUTHORITY_FIELDS = (
    (
        "research_decision_package_ref",
        "research_decision_package_version",
        "research_decision_package_sha256",
    ),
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


def configured_task_authority_resolver() -> object | None:
    return _TASK_AUTHORITY_RESOLVER


_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_ACTIVE_DECISION_CONTEXT: ContextVar[object | None] = ContextVar(
    "chem_compute_active_decision_context", default=None
)
_ACTIVE_DECISION_AUTHORITY_RECEIPT: ContextVar[JsonDict | None] = ContextVar(
    "chem_compute_active_decision_authority_receipt", default=None
)
_INTERNAL_EXECUTION_SCOPE: ContextVar[bool] = ContextVar(
    "chem_compute_internal_execution_scope", default=False
)

_EXECUTION_TOOL_NAMES = frozenset(
    {
        "chem_compute_real_run_submit",
        "chem_compute_real_run_collect",
        "chem_compute_real_run_cancel",
        # Parsing and qualification are execution-chain stages: their
        # receipts must remain bound to the same durable authority.
        "chem_compute_real_run_parse",
        "chem_compute_real_run_qualify",
        "chem_compute_real_run_record",
        "chem_compute_project_analyze",
        # Engine-specific execution and input-materialization entrypoints do
        # not all contain a scheduler verb, so keep them explicit here.
        "md_engine_gromacs_remote_smoke",
        "md_engine_gromacs_run",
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
        # Catalogued remote and engine utilities are execution-facing even
        # when their names do not contain the generic scheduler markers.
        "remote_run_with_modules",
        "remote_rehome_own_pending_gaussian_job",
        "vtst_run_script",
        "vaspkit_run_task",
        "vaspkit_generate_kpoints",
        "vaspkit_dos_postprocess",
        "vaspkit_band_postprocess",
        "vaspkit_neb_postprocess",
        # Local VASP modeling adapters consume the same persisted scientific
        # decisions before producing candidate structures or derived evidence.
        "vasp_modeling_slab_candidates",
        "vasp_modeling_adsorption_sites",
        "vasp_modeling_adsorbate_candidates",
        "vasp_modeling_supercell",
        "vasp_modeling_defect_candidates",
        "vasp_modeling_neb_interpolate",
        "vasp_modeling_geometry_preoptimize",
        "vasp_modeling_neb_optimize",
        "vasp_modeling_phonon_displacements",
        "vasp_modeling_phonon_analyze",
        "vasp_modeling_elastic_strains",
        "vasp_modeling_elastic_analyze",
        "vasp_modeling_defect_formation_energy",
        "vasp_modeling_pyxtal_candidates",
        "vasp_modeling_genetic_search",
        "vasp_modeling_preoptimize_candidates",
        "vasp_modeling_import_remote_mlip_relaxation",
        "vasp_modeling_rank_candidates",
        "vasp_modeling_reevaluation_render",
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
_ASSIST_CAPABLE_TOOL_NAMES = frozenset(
    {
        # Local previews and result interpretation do not create a scheduler
        # job or a publication claim.
        "chem_compute_real_run_parse",
        "chem_compute_real_run_qualify",
        # Queue/node/task inspection is a read-only operational view.  It is
        # useful before a decision package exists and must remain available
        # without the full execution authority chain.
        "monitor_vasp_campaign_readonly",
        "vasp_input_bundle_compile",
        "mlip_score_structure",
        "mlip_relax_short",
        # Pure local structure candidate generation and analysis.  These
        # return engineering-validation output and do not materialize or
        # submit a VASP calculation.
        "vasp_modeling_slab_candidates",
        "vasp_modeling_adsorption_sites",
        "vasp_modeling_adsorbate_candidates",
        "vasp_modeling_supercell",
        "vasp_modeling_defect_candidates",
        "vasp_modeling_neb_interpolate",
        "vasp_modeling_phonon_displacements",
        "vasp_modeling_phonon_analyze",
        "vasp_modeling_elastic_strains",
        "vasp_modeling_elastic_analyze",
        "vasp_modeling_defect_formation_energy",
        "vasp_modeling_pyxtal_candidates",
        "vasp_modeling_rank_candidates",
        "vasp_modeling_import_remote_mlip_relaxation",
    }
)
_READ_ONLY_TOOL_NAMES = frozenset({"ml_train_profile", "vasp_restart_plan", "prepare_vasp_restart"})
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
    *,
    server: str,
    tool: str,
    arguments: JsonDict | None = None,
    mode: ExecutionMode | str | None = None,
) -> bool:
    """Return whether a call must carry the persisted authority references."""

    canonical_server = server.strip().lower()
    canonical_tool = tool.strip().lower()
    try:
        effective_mode = (
            configured_execution_mode()
            if mode is None
            else normalize_execution_mode(mode, default=ExecutionMode.CONTROLLED)
        )
    except ValueError:
        effective_mode = ExecutionMode.CONTROLLED
    call_arguments = arguments if isinstance(arguments, dict) else {}
    if (
        effective_mode in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}
        and canonical_tool in _ASSIST_CAPABLE_TOOL_NAMES
    ):
        if canonical_tool == "vasp_input_bundle_compile":
            return call_arguments.get("write") is True
        return False
    if (
        effective_mode in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}
        and canonical_tool == "md_engine_gromacs_run"
    ):
        operation = str(call_arguments.get("operation") or "").strip().lower()
        # The engine handler applies operation-specific resource, transport,
        # and path checks. Ordinary GROMACS exploration therefore stays out of
        # the full decision/lifecycle authority chain for preview, scheduler
        # observation, bounded collection, analysis, and the short submit
        # path. Over-cap or unsafe requests still fail closed before remote
        # transport; controlled mode keeps the complete authority chain.
        if not operation:
            # Discovery has no operation payload. Keep the published schema
            # usable in assist mode; a real call still requires `operation`
            # through the tool schema before reaching this policy.
            return False
        return operation not in {"preview", "submit", "status", "collect", "analyze"}
    if (
        effective_mode in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}
        and canonical_server == "compute"
        and canonical_tool
        in {
            "chem_compute_project_submit",
            "chem_compute_project_collect",
            "chem_compute_project_analyze",
        }
    ):
        engine = str(call_arguments.get("engine") or "").strip().lower()
        if canonical_tool == "chem_compute_project_submit":
            backend = str(call_arguments.get("backend") or "remote").strip().lower()
            return not (
                engine == "md" and backend != "local" and call_arguments.get("execute") is True
            )
        return engine not in {"md", "gaussian", "vasp"}
    # Diagnostics and explicit dry-run previews inspect existing files only;
    # they do not cross the execution authority boundary until a caller asks
    # for a write, transfer, or submission.
    if canonical_tool.startswith("diagnose_") or canonical_tool.startswith("audit_"):
        return False
    if (
        canonical_tool == "prepare_vasp_restart"
        and arguments is not None
        and not arguments.get("write")
        and arguments.get("dry_run", False)
    ):
        return False
    if canonical_tool in _READ_ONLY_TOOL_NAMES:
        return False
    if canonical_server in {"authorization", "design-kb", "legacy-reuse"}:
        return False
    if canonical_tool in _EXECUTION_TOOL_NAMES:
        return True
    if any(marker in canonical_tool for marker in _EXECUTION_MARKERS):
        return True
    if any(marker in canonical_tool for marker in _READ_ONLY_MARKERS):
        return False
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
                or not all(
                    isinstance(item, int) and not isinstance(item, bool) and item >= 1
                    for item in value
                )
            ):
                invalid.append(field)
        elif field == "parameter_decision_set_sha256":
            if (
                not isinstance(value, list)
                or not value
                or not all(
                    isinstance(item, str) and _SHA256_RE.fullmatch(item.strip()) for item in value
                )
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
    resolve_execution_context = getattr(task_resolver, "resolve_execution_context", None)
    if not callable(resolve_execution_context):
        return {
            "ok": False,
            "code": "decision_authority_unresolved",
            "reason": "persistent TaskCenter/StateCenter resolver is not configured",
            "authority_readback_performed": False,
        }
    if getattr(task_resolver, "decision_resolver", None) is not resolver:
        return {
            "ok": False,
            "code": "decision_authority_unresolved",
            "reason": "decision and TaskCenter/StateCenter resolvers are not one authority",
            "authority_readback_performed": False,
        }
    if getattr(task_resolver, "store", None) is not getattr(resolver, "store", None):
        return {
            "ok": False,
            "code": "decision_authority_unresolved",
            "reason": "decision and TaskCenter/StateCenter stores do not match",
            "authority_readback_performed": False,
        }
    try:
        receipt = resolve_execution_context(context)
    except Exception as exc:
        return {
            "ok": False,
            "code": "decision_authority_unresolved",
            "reason": type(exc).__name__,
            "authority_readback_performed": True,
        }
    if not isinstance(receipt, dict):
        return {
            "ok": False,
            "code": "decision_authority_unresolved",
            "reason": "persistent authority returned an invalid receipt",
            "authority_readback_performed": True,
        }
    expected_bindings = (
        "task_graph_ref",
        "task_node_ref",
        "task_center_admission_ref",
        "state_center_snapshot_ref",
        "state_center_snapshot_sha256",
    )
    if any(receipt.get(field) != context[field] for field in expected_bindings):
        return {
            "ok": False,
            "code": "decision_authority_unresolved",
            "reason": "persistent authority receipt does not match requested state bindings",
            "authority_readback_performed": True,
        }
    return {
        "ok": True,
        "authority_readback_performed": True,
        **receipt,
    }


def authority_error(
    context: object,
    *,
    require_readback: bool = False,
    readback: JsonDict | None = None,
) -> JsonDict | None:
    if require_readback and readback is None:
        readback = readback_decision_authority(context)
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


def active_decision_authority_receipt() -> JsonDict | None:
    receipt = _ACTIVE_DECISION_AUTHORITY_RECEIPT.get()
    return deepcopy(receipt) if receipt is not None else None


def internal_execution_scope_active() -> bool:
    return _INTERNAL_EXECUTION_SCOPE.get()


@contextmanager
def decision_authority_scope(context: object, receipt: JsonDict | None = None):
    context_token = _ACTIVE_DECISION_CONTEXT.set(context)
    receipt_token = _ACTIVE_DECISION_AUTHORITY_RECEIPT.set(
        deepcopy(receipt) if receipt is not None else None
    )
    try:
        yield
    finally:
        _ACTIVE_DECISION_AUTHORITY_RECEIPT.reset(receipt_token)
        _ACTIVE_DECISION_CONTEXT.reset(context_token)


@contextmanager
def internal_execution_scope():
    token = _INTERNAL_EXECUTION_SCOPE.set(True)
    try:
        yield
    finally:
        _INTERNAL_EXECUTION_SCOPE.reset(token)
