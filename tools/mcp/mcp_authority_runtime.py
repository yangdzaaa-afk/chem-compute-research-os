"""Persistent authority resolver composition and safe configuration diagnostics."""
from __future__ import annotations

import hashlib
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from chem_compute_core.execution_mode import ExecutionMode, configured_execution_mode
from chem_mcp_shared import JsonDict
from execution_authority import (
    configure_decision_authority_resolver,
    configure_task_authority_resolver,
    configured_decision_authority_resolver,
    configured_task_authority_resolver,
)
from mcp_identity import runtime_server_version as runtime_server_version
from mcp_paths import PROJECT_ROOT as PROJECT_ROOT
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    configured_authorization_context,
)

_PERSISTENT_AUTHORITY_STATUS: JsonDict = {
    "status": "not_configured",
    "configured": False,
    "execution_mode": configured_execution_mode().value,
    "configuration_source": None,
    "project_root": str(PROJECT_ROOT),
    "evidence_root": None,
    "authority_database": None,
    "source_path": str(Path(__file__).resolve()),
    "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "runtime_version": runtime_server_version(),
    "module_path": str(Path(__file__).resolve()),
    "python_executable": str(Path(sys.executable).resolve()),
    "working_directory": str(Path.cwd()),
    "process_id": os.getpid(),
    "process_started_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    "next_step": "Start the source MCP entrypoint or call the authority status tool.",
}


def authority_configuration_status() -> JsonDict:
    """Return a safe, read-only explanation of the current authority setup."""

    status = dict(_PERSISTENT_AUTHORITY_STATUS)
    status["execution_mode"] = configured_execution_mode().value
    status["authority_required"] = configured_execution_mode() is ExecutionMode.CONTROLLED
    status["decision_resolver_configured"] = bool(configured_decision_authority_resolver())
    task_resolver = configured_task_authority_resolver()
    status["task_authority_resolver_configured"] = bool(task_resolver)
    store = getattr(task_resolver, "store", None)
    database_path = getattr(store, "database_path", None)
    if database_path is not None:
        status["authority_database"] = str(Path(database_path).resolve())
    return status


def _record_authority_configuration_status(**updates: object) -> JsonDict:
    _PERSISTENT_AUTHORITY_STATUS.update(updates)
    return authority_configuration_status()


def _authority_error_with_diagnostics(error: JsonDict | None) -> JsonDict | None:
    if error is None:
        return None
    enriched = dict(error)
    details = dict(enriched.get("details") or {})
    details.setdefault("authority_configuration", authority_configuration_status())
    enriched["details"] = details
    return enriched


def _configure_persistent_authority_from_environment(
    *, execution_mode: ExecutionMode | None = None
) -> JsonDict:
    """Configure one durable execution authority when its controlled profile is explicit.

    The source MCP process must not guess a database outside the active project
    or write authority into the development tree. When both explicit roots are
    absent, derive them from the active project; when only one is supplied,
    remain fail-closed. Tests may inject isolated resolvers explicitly.
    """

    configure_decision_authority_resolver(None)
    configure_task_authority_resolver(None)
    database_value = os.environ.get("CHEM_COMPUTE_AUTHORITY_DB", "").strip()
    evidence_value = os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT", "").strip()
    execution_mode = execution_mode or configured_execution_mode()
    configuration_source = "environment" if database_value or evidence_value else "project"
    status: JsonDict = {
        "status": "error",
        "configured": False,
        "execution_mode": execution_mode.value,
        "configuration_source": configuration_source,
        "project_root": os.environ.get("CHEM_COMPUTE_PROJECT_ROOT", "").strip()
        or str(Path.cwd().resolve()),
        "evidence_root": evidence_value or None,
        "authority_database": database_value or None,
        "source_path": str(Path(__file__).resolve()),
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "runtime_version": runtime_server_version(),
        "module_path": str(Path(__file__).resolve()),
        "python_executable": str(Path(sys.executable).resolve()),
        "working_directory": str(Path.cwd().resolve()),
        "process_id": os.getpid(),
        "process_started_at": _PERSISTENT_AUTHORITY_STATUS.get("process_started_at"),
    }
    if execution_mode is not ExecutionMode.CONTROLLED:
        status["status"] = "not_required"
        status["next_step"] = (
            "Daily calls use operation-level safety checks. Persistent research authority "
            "is initialized on demand for explicit controlled calls."
        )
        _record_authority_configuration_status(**status)
        return authority_configuration_status()
    _record_authority_configuration_status(**status)
    try:
        if bool(database_value) != bool(evidence_value):
            raise AuthorizationTicketRootPolicyError(
                "authority_configuration_incomplete",
                details={"required": ["CHEM_COMPUTE_AUTHORITY_DB", "CHEM_COMPUTE_EVIDENCE_ROOT"]},
            )
        if database_value and evidence_value:
            db_path = Path(database_value).expanduser().resolve()
            evidence_path = Path(evidence_value).expanduser().resolve()
            project_path = PROJECT_ROOT
        else:
            context = configured_authorization_context()
            project_path = Path(context["project_root"]).expanduser().resolve()
            evidence_path = Path(context["evidence_root"]).expanduser().resolve()
            db_path = (evidence_path / "decision_records" / "authority.sqlite3").resolve()
        status.update(
            {
                "project_root": str(project_path),
                "evidence_root": str(evidence_path),
                "authority_database": str(db_path),
            }
        )
        if (
            not db_path.is_absolute()
            or not evidence_path.is_absolute()
            or not evidence_path.is_dir()
        ):
            raise ValueError(
                "authority paths must be absolute and evidence_root must be a directory"
            )
        if not db_path.is_relative_to(evidence_path):
            raise ValueError("authority database must be inside evidence_root")
        from chem_compute_campaign.research_decision import (
            CampaignSpecModel,
            MethodDecisionModel,
            ModelingDecisionModel,
            ParameterDecisionSetModel,
            ResearchDecisionPackageModel,
        )
        from chem_compute_campaign.task_graph import ResearchDecisionTaskGraphModel

        from chem_compute_ops import (
            DecisionAuthorityResolver,
            PersistentExecutionAuthorityModels,
            PersistentExecutionAuthorityResolver,
            PersistentTaskAuthority,
            SqliteDurableStateStore,
        )

        store = SqliteDurableStateStore(database_path=db_path)
        decision_resolver = DecisionAuthorityResolver(store=store)
        task_authority = PersistentTaskAuthority(store=store)
        models = PersistentExecutionAuthorityModels(
            research_decision_package=ResearchDecisionPackageModel,
            method_decision=MethodDecisionModel,
            modeling_decision=ModelingDecisionModel,
            parameter_decision_set=ParameterDecisionSetModel,
            campaign_spec=CampaignSpecModel,
            task_graph=ResearchDecisionTaskGraphModel,
        )
        composite = PersistentExecutionAuthorityResolver(
            decision_resolver=decision_resolver,
            task_authority=task_authority,
            models=models,
        )
        configure_decision_authority_resolver(decision_resolver)
        configure_task_authority_resolver(composite)
    except Exception as exc:
        status.update(
            {
                "error": {
                    "code": getattr(exc, "code", "authority_initialization_failed"),
                    "type": type(exc).__name__,
                    "message": str(exc),
                    "details": dict(getattr(exc, "details", {}) or {}),
                },
                "next_step": "Fix the reported project/evidence/database configuration, then restart the MCP.",
            }
        )
        _record_authority_configuration_status(**status)
        return authority_configuration_status()
    status.update(
        {
            "status": "ready",
            "configured": True,
            "next_step": "The persistent authority is ready for calls that provide a valid decision context.",
        }
    )
    _record_authority_configuration_status(**status)
    return authority_configuration_status()


def _ensure_controlled_authority(mode: ExecutionMode, context: object) -> None:
    if (
        mode is ExecutionMode.CONTROLLED
        and context is not None
        and configured_decision_authority_resolver() is None
        and configured_task_authority_resolver() is None
    ):
        _configure_persistent_authority_from_environment(execution_mode=mode)


def chem_compute_authority_status(arguments: JsonDict) -> JsonDict:
    _ = arguments
    return {
        "contract_version": "chem.mcp.authority-status.v1",
        **authority_configuration_status(),
        "can_promote_to_success": False,
    }
