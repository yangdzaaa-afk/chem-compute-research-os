from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import posixpath
import re
import shlex
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import anyio
import jsonschema
import yaml
from canonical_parsing import (
    canonical_parser_schema,
    collect_canonical_sources,
    parse_canonical_result,
)
from chem_compute_core.collection_source_attestation import (
    RemoteCollectionObservationV1,
    RemoteCollectionSourceAttestationV1,
)
from chem_compute_core.contracts import CanonicalExecutionChain, DomainRef, RunnerSubmitResult
from chem_compute_core.execution_lifecycle import (
    CollectedArtifactIdentity,
    ExecutionActionKind,
    ExecutionAttemptRecord,
    ExecutionLifecycleStage,
    lifecycle_transition_allowed,
)
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    execution_mode_scope,
    normalize_execution_mode,
)
from chem_compute_core.file_output import publish_new_bytes
from chem_compute_core.monitor_snapshot import MonitorSnapshotReceipt
from chem_compute_core.recovery_receipts import (
    RecoveryActionDecision,
    RecoveryAttemptReceipt,
    RecoveryProposalReceipt,
    completion_receipt_blockers,
    evaluate_recovery_action,
)
from chem_compute_core.stage_response import stage_response_from_payload
from chem_compute_core.text_hygiene import (
    RESULT_OR_BINARY_NAMES,
    RESULT_OR_BINARY_SUFFIXES,
    TEXT_INPUT_NAMES,
    TEXT_INPUT_SUFFIXES,
    UTF8_BOM,
    TextHygienePolicy,
    normalize_text_inputs_in_workdir,
    scan_text_inputs_in_workdir,
    write_text_lf,
)
from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportMissingPolicy,
    TransportObservationError,
    TransportOperation,
    TransportPathDomain,
    TransportPathObservation,
    TransportPathStatus,
)
from chem_compute_md.msd_profile import GromacsMsdParameters
from chem_compute_md.rdf_profile import GromacsRdfParameters
from chem_compute_ops.ssh_slurm_runner import SshSlurmTransportProfile
from chem_mcp_shared import (
    B_DRIVE_DEFECTS_PYTHON,
    B_DRIVE_MAIN_PYTHON,
    B_DRIVE_MD_POST_PYTHON,
    B_DRIVE_PYPROCAR_PYTHON,
    REMOTE_DEFAULT_TARGET,
    REMOTE_PROFILE_ID,
    REMOTE_PROJECT_ROOT,
    REMOTE_TARGET_ALIASES,
    JsonDict,
    ToolHandler,
    ToolSpec,
    build_guarded_remote_tail_command,
    extract_remote_path_probe_marker,
    gaussian_module_probe_command,
    is_remote_sensitive_content_name,
    parse_gaussian_module_probe,
    project_transport_receipt,
    remote_read_path_blocker,
)
from chem_mcp_shared import local_command_path as resolve_local_command
from chem_mcp_shared import normalize_remote_target as resolve_remote_target
from daily_execution import call_with_output_guard, local_output_block
from execution_authority import (
    DECISION_CONTEXT_FIELDS,
    active_decision_authority_receipt,
    active_decision_context,
    active_execution_attempt,
    authority_error,
    configure_decision_authority_resolver,
    configure_task_authority_resolver,
    configured_decision_authority_resolver,
    configured_task_authority_resolver,
    decision_authority_scope,
    execution_attempt_scope,
    execution_authority_required,
    internal_execution_scope,
    internal_execution_scope_active,
    readback_decision_authority,
)
from gaussian_recovery_ledger import recovery_ledger_operation, remote_ledger_script
from mcp.server import InitializationOptions, NotificationOptions, Server
from mcp.server.stdio import stdio_server
from project_background import background_monitor_tools
from project_tasks import latest_task, project_task_call, project_task_tools
from pydantic import ValidationError
from quantum_failure_diagnosis import quantum_failure_diagnosis
from quantum_job_status import scheduler_observation
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    authorization_record_execution,
    authorization_root_error_payload,
    configured_authorization_context,
    issue_project_operation_ticket,
    path_in_scope,
    project_authorization_call,
    project_authorization_scope,
    resolve_project_root,
    validate_authorization_ticket_scope,
    validate_project_lease_scope,
)
from servers.remote_monitor_snapshot import MONITOR_MAX_JOB_IDS, MONITOR_MAX_WORKDIRS

from mcp import types as mcp_types

RUNTIME_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_REPO_ROOT") or Path(__file__).resolve().parents[2]
).resolve()


DEFAULT_DESIGN_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_DESIGN_ROOT") or PROJECT_ROOT / "design"
).resolve()
DEFAULT_DESIGN_DB = DEFAULT_DESIGN_ROOT / ".kb" / "design_kb.sqlite"
DEFAULT_LEGACY_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_LEGACY_ROOT") or PROJECT_ROOT / "legacy"
).resolve()
DEFAULT_AUDIT_ROOT = DEFAULT_DESIGN_ROOT / "07_附录" / "08_本机_远端_Codex工具能力审计_2026-06-22"
DEFAULT_PROVIDER = "siliconflow"
DEFAULT_MODEL = "Qwen/Qwen3-VL-Embedding-8B"
VASP_COLLECT_DEFAULT_ARTIFACTS = [
    "OUTCAR",
    "OSZICAR",
    "CONTCAR",
    "vasprun.xml",
    "vasp.err",
    "XDATCAR",
    "DOSCAR",
    "EIGENVAL",
    "PROCAR",
]
GAUSSIAN_COLLECT_DEFAULT_ARTIFACTS = [
    "*.log",
    "*.out",
    "*.err",
    "*.chk",
    "*.fchk",
    "*.cube",
    "*.wfn",
    "*.wfx",
    "fort.*",
]
TEXT_SUFFIXES = {".md", ".txt", ".py", ".yaml", ".yml", ".json", ".toml", ".ps1", ".bat", ".cmd"}
SKIP_DIR_NAMES = {".git", ".venv", "__pycache__", "node_modules", ".mypy_cache", ".ruff_cache"}
SERVER_CHOICES = [
    "compute",
    "design-kb",
    "legacy-reuse",
    "local-runtime",
    "wsl-runtime",
    "remote-cluster",
    "remote-transfer",
    "vaspkit-vtst",
    "authorization",
    "repair-verify",
    "vasp",
    "structure",
    "defect",
    "electronic-post",
    "visualization",
    "gaussian",
    "md-engine",
    "md-analysis",
    "ml-data",
    "mlip",
    "literature-source",
    "codex-ops",
    "ml-train",
    "knowledge-claim",
    "report-render",
    "notebook-experiment",
    "qc-workflow",
    "reaction-profile",
    "spectroscopy",
    "method-advisor",
]
SERVER_MODULES = {
    "authorization": "authorization",
    "repair-verify": "repair_verify",
    "vasp": "vasp",
    "structure": "structure",
    "defect": "defect",
    "electronic-post": "electronic_post",
    "visualization": "visualization",
    "gaussian": "gaussian",
    "md-engine": "md_engine",
    "md-analysis": "md_analysis",
    "ml-data": "ml_data",
    "mlip": "mlip",
    "literature-source": "literature_source",
    "codex-ops": "codex_ops",
    "ml-train": "ml_train",
    "knowledge-claim": "knowledge_claim",
    "report-render": "report_render",
    "notebook-experiment": "notebook_experiment",
    "qc-workflow": "qc_workflow",
    "reaction-profile": "reaction_profile",
    "spectroscopy": "spectroscopy",
    "method-advisor": "method_advisor",
}
MCP_PROTOCOL_VERSION = "0.1.0"


def runtime_server_version() -> str:
    """Return a traceable protocol version for source and installed copies."""
    commit = os.environ.get("CHEM_COMPUTE_SOURCE_COMMIT", "").strip()
    if commit:
        return f"{MCP_PROTOCOL_VERSION}+{commit[:12]}"
    digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]
    return f"{MCP_PROTOCOL_VERSION}+sha256.{digest}"


_REMOTE_CLUSTER_HANDLERS: Any | None = None
VASP_REMOTE_CLUSTER_PROXY_TOOLS = {
    "classify_vasp_campaign",
    "classify_vasp_campaign_dag",
    "monitor_vasp_campaign_readonly",
    "preflight_vasp_submission_strategy",
    "remote_submit_canonical_vasp_task",
    "submit_canonical_vasp_task",
    "vasp_compute_task_audit",
    "vasp_task_family_check",
    "vasp_task_readiness_audit",
    "vasp_validate_input_set",
    "vasp_materialize_input_bundle",
}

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chem Compute project MCP servers.")
    parser.add_argument(
        "--server",
        required=True,
        choices=SERVER_CHOICES,
        help="Which project MCP server to expose over stdio.",
    )
    args = parser.parse_args(argv)
    _configure_persistent_authority_from_environment()
    _preload_configured_structure_review_runtime(args.server)
    anyio.run(run_sdk_mcp_server, args.server)
    return 0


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


def _preload_configured_structure_review_runtime(server: str) -> None:
    if server not in {"compute", "structure"}:
        return
    installation_root = os.environ.get("CHEM_COMPUTE_INSTALL_ROOT")
    if not installation_root:
        return
    config_path = Path(installation_root).resolve() / "config" / "structure-review-runtime.json"
    if not config_path.is_file():
        return
    importlib.import_module("pymatgen.io.vasp")


def _ensure_controlled_authority(mode: ExecutionMode, context: object) -> None:
    if (
        mode is ExecutionMode.CONTROLLED
        and context is not None
        and configured_decision_authority_resolver() is None
        and configured_task_authority_resolver() is None
    ):
        _configure_persistent_authority_from_environment(execution_mode=mode)


async def run_sdk_mcp_server(server: str) -> None:
    server_name = f"chem-{server}-mcp"
    tools = build_tools(server)
    app = Server(server_name)

    @app.list_tools()
    async def list_tools() -> list[mcp_types.Tool]:
        return [mcp_sdk_tool(server, tool) for tool in tools.values()]

    @app.call_tool(validate_input=False)
    async def call_tool(
        name: str, arguments: dict[str, Any] | None
    ) -> mcp_types.CallToolResult | JsonDict:
        call_arguments = dict(arguments or {})
        execution_binding = call_arguments.pop("execution_binding", None)
        execution_mode = call_arguments.pop("execution_mode", None)
        outcome = await anyio.to_thread.run_sync(
            lambda: invoke_mcp_tool(
                server,
                name,
                tools,
                call_arguments,
                execution_mode=execution_mode,
                execution_binding=execution_binding
                if isinstance(execution_binding, dict)
                else None,
            )
        )
        if outcome["call_status"] == "error":
            return mcp_error_call_result(outcome)
        return mcp_success_call_result(outcome["payload"])

    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name=server_name,
                server_version=runtime_server_version(),
                capabilities=app.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )


def mcp_tool_compatibility_prefixes(server: str) -> tuple[str, ...]:
    server_underscore = server.replace("-", "_")
    server_dash = server.replace("_", "-")
    return (
        f"mcp__chem_{server_underscore}.",
        f"mcp__chem_{server_underscore}__",
        f"mcp__chem_{server_underscore}_",
        f"mcp__chem_{server_underscore}",
        f"mcp__chem-{server_dash}.",
        f"mcp__chem-{server_dash}__",
        f"mcp__chem-{server_dash}-",
        f"mcp__chem-{server_dash}",
    )


def normalize_tool_call_name(server: str, name: str, tools: dict[str, ToolSpec]) -> str:
    if name in tools:
        return name
    for prefix in mcp_tool_compatibility_prefixes(server):
        if name.startswith(prefix):
            candidate = name[len(prefix) :].lstrip("._-")
            if candidate in tools:
                return candidate
    return name


def mcp_dispatch_schema(schema: JsonDict) -> JsonDict:
    return json.loads(json.dumps(schema))


def mcp_tool_input_schema(
    server: str,
    tool: ToolSpec,
    *,
    mode: ExecutionMode | str | None = None,
    arguments: JsonDict | None = None,
) -> JsonDict:
    schema = mcp_dispatch_schema(tool.input_schema)
    schema_mode = configured_execution_mode() if mode is None else normalize_execution_mode(mode)
    controlled_required = execution_authority_required(
        server=server, tool=tool.name, arguments=arguments, mode=schema_mode
    )
    strict_path = execution_authority_required(
        server=server, tool=tool.name, arguments=arguments, mode=ExecutionMode.CONTROLLED
    )
    if not strict_path:
        return schema
    properties = schema.setdefault("properties", {})
    if tool.name == "vasp_input_bundle_compile" or tool.name.startswith("gaussian_render_"):
        properties.setdefault("project_root", {"type": "string", "minLength": 1})
    properties["execution_mode"] = {
        "type": "string",
        "enum": [item.value for item in ExecutionMode],
        "default": schema_mode.value,
    }
    if schema_mode is not ExecutionMode.CONTROLLED:
        return schema
    decision_context_schema = {
        "type": "object",
        "properties": {
            "research_decision_package_ref": {"type": "string", "minLength": 1},
            "research_decision_package_version": {"type": "integer", "minimum": 1},
            "research_decision_package_sha256": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
            "method_decision_ref": {"type": "string", "minLength": 1},
            "method_decision_version": {"type": "integer", "minimum": 1},
            "method_decision_sha256": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
            "modeling_decision_ref": {"type": "string", "minLength": 1},
            "modeling_decision_version": {"type": "integer", "minimum": 1},
            "modeling_decision_sha256": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
            "parameter_decision_set_refs": {
                "type": "array",
                "minItems": 1,
                "items": {"type": "string", "minLength": 1},
            },
            "parameter_decision_set_versions": {
                "type": "array",
                "minItems": 1,
                "items": {"type": "integer", "minimum": 1},
            },
            "parameter_decision_set_sha256": {
                "type": "array",
                "minItems": 1,
                "items": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
            },
            "task_graph_ref": {"type": "string", "minLength": 1},
            "task_node_ref": {"type": "string", "minLength": 1},
            "task_center_admission_ref": {"type": "string", "minLength": 1},
            "state_center_snapshot_ref": {"type": "string", "minLength": 1},
            "state_center_snapshot_sha256": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
        },
        "required": list(DECISION_CONTEXT_FIELDS),
        "additionalProperties": False,
    }
    properties["decision_context"] = decision_context_schema
    properties["execution_binding"] = {
        "type": "object",
        "properties": {
            "attempt_ref": {"type": "string", "minLength": 1},
            "action_id": {"type": "string", "minLength": 1},
            "action_kind": {
                "type": "string",
                "enum": [item.value for item in ExecutionActionKind],
            },
            "attempt_number": {"type": "integer", "minimum": 1},
            "authorization_ref": {
                "type": "object",
                "properties": {
                    "ref_id": {"type": "string", "minLength": 1},
                    "ref_type": {"type": "string", "minLength": 1},
                },
                "required": ["ref_id", "ref_type"],
                "additionalProperties": False,
            },
            "input_refs": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "properties": {
                        "ref_id": {"type": "string", "minLength": 1},
                        "ref_type": {"type": "string", "minLength": 1},
                    },
                    "required": ["ref_id", "ref_type"],
                    "additionalProperties": False,
                },
            },
            "input_sha256": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
            "idempotency_key": {"type": "string", "minLength": 1},
        },
        "required": [
            "attempt_ref",
            "action_kind",
            "authorization_ref",
            "input_refs",
            "input_sha256",
        ],
        "additionalProperties": False,
    }
    required = list(schema.get("required") or [])
    if controlled_required and "decision_context" not in required:
        required.append("decision_context")
    schema["required"] = required
    return schema


def mcp_tool_compatibility_aliases(server: str, canonical_name: str) -> list[str]:
    return [f"{prefix}{canonical_name}" for prefix in mcp_tool_compatibility_prefixes(server)]


def json_schema_defaults(schema: JsonDict) -> JsonDict:
    defaults: JsonDict = {}
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return defaults
    for name, child in properties.items():
        if not isinstance(child, dict):
            continue
        if "default" in child:
            defaults[name] = child["default"]
            continue
        nested = json_schema_defaults(child)
        if nested:
            defaults[name] = nested
    return defaults


def minimal_json_schema_value(schema: JsonDict) -> Any:
    if "default" in schema:
        return schema["default"]
    examples = schema.get("examples")
    if isinstance(examples, list) and examples:
        return examples[0]
    enum = schema.get("enum")
    if isinstance(enum, list) and enum:
        return enum[0]
    if "const" in schema:
        return schema["const"]
    expected_type = schema.get("type")
    if isinstance(expected_type, list):
        expected_type = next((item for item in expected_type if item != "null"), "null")
    if expected_type == "object":
        properties = schema.get("properties") or {}
        return {
            name: minimal_json_schema_value(properties[name])
            for name in schema.get("required") or []
            if isinstance(properties.get(name), dict)
        }
    if expected_type == "array":
        item_schema = schema.get("items")
        minimum = int(schema.get("minItems") or 0)
        if minimum > 0 and isinstance(item_schema, dict):
            return [minimal_json_schema_value(item_schema) for _ in range(minimum)]
        return []
    if expected_type == "string":
        return "example"
    if expected_type == "integer":
        return int(schema.get("minimum") or 0)
    if expected_type == "number":
        return float(schema.get("minimum") or 0.0)
    if expected_type == "boolean":
        return False
    return None


def mcp_tool_examples(tool: ToolSpec) -> list[JsonDict]:
    if tool.examples:
        return [dict(example) for example in tool.examples]
    example = minimal_json_schema_value(tool.input_schema)
    return [example if isinstance(example, dict) else {}]


def mcp_sdk_tool(server: str, tool: ToolSpec) -> mcp_types.Tool:
    aliases = mcp_tool_compatibility_aliases(server, tool.name)
    input_schema = mcp_tool_input_schema(server, tool, mode=configured_execution_mode())
    annotations = (
        mcp_types.ToolAnnotations.model_validate(tool.annotations)
        if tool.annotations is not None
        else None
    )
    return mcp_types.Tool(
        name=tool.name,
        description=tool.description,
        inputSchema=input_schema,
        outputSchema=tool.output_schema,
        annotations=annotations,
        _meta={
            "chem.compute/contractVersion": "chem.mcp.discovery.v1",
            "chem.compute/canonicalName": tool.name,
            "chem.compute/compatibilityAliases": aliases,
            "chem.compute/aliasStatus": "deprecated",
        },
        examples=mcp_tool_examples(tool),
        defaults=json_schema_defaults(input_schema),
    )


def mcp_tool_discovery_row(
    server: str, tool: ToolSpec, *, mode: ExecutionMode | str | None = None
) -> JsonDict:
    input_schema = mcp_tool_input_schema(
        server, tool, mode=configured_execution_mode() if mode is None else mode
    )
    return {
        "name": tool.name,
        "canonical_name": tool.name,
        "description": tool.description,
        "inputSchema": input_schema,
        "outputSchema": tool.output_schema,
        "annotations": dict(tool.annotations or {}),
        "examples": mcp_tool_examples(tool),
        "defaults": json_schema_defaults(input_schema),
        "compatibility_aliases": mcp_tool_compatibility_aliases(server, tool.name),
        "alias_status": "deprecated",
    }


def mcp_expected_fields(schema: JsonDict) -> list[str]:
    return sorted(str(item) for item in schema.get("required") or [])


def canonical_mcp_error(
    *,
    code: str,
    message: str,
    details: JsonDict | None = None,
    expected_fields: list[str] | None = None,
    retryable: bool = False,
) -> JsonDict:
    return {
        "contract_version": "chem.mcp.error.v1",
        "code": code,
        "message": message,
        "retryable": retryable,
        "details": dict(details or {}),
        "expected_fields": list(expected_fields or []),
    }


def mcp_business_result_status(payload: JsonDict) -> str:
    gate = payload.get("gate")
    gate_status = gate.get("status") if isinstance(gate, dict) else None
    raw_status = (
        str(payload.get("status") or payload.get("call_status") or gate_status or "")
        .strip()
        .lower()
    )
    if raw_status in {"block", "blocked"}:
        return "blocked"
    if raw_status in {
        "error",
        "failed",
        "failure",
        "invalid",
        "parse_empty",
        "remote_unreachable",
        "permission_denied",
        "scheduler_mismatch",
    }:
        return "failed"
    if raw_status in {"partial", "partial_ok", "partial_failed", "warning", "warn"}:
        return "partial"
    if raw_status:
        return "ok"
    return "unknown"


def _execution_lifecycle_authority() -> tuple[object, object] | None:
    resolver = configured_task_authority_resolver()
    task_authority = getattr(resolver, "task_authority", None)
    if resolver is None or not callable(getattr(task_authority, "write_execution_attempt", None)):
        return None
    return resolver, task_authority


def _auto_execution_binding(
    *,
    arguments: JsonDict,
    context: object,
    authority_receipt: JsonDict | None,
    canonical_tool: str,
) -> JsonDict:
    """Create internal lifecycle identity from a user-level tool call."""

    context_dict = context if isinstance(context, dict) else {}
    task_seed = str(
        arguments.get("logical_task_id")
        or arguments.get("run_ref")
        or context_dict.get("task_node_ref")
        or (authority_receipt or {}).get("task_ref_id")
        or canonical_tool
    )
    input_payload = {"task": task_seed, "arguments": arguments}
    input_sha256 = hashlib.sha256(
        json.dumps(input_payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    attempt_digest = hashlib.sha256(f"{task_seed}:{input_sha256}".encode()).hexdigest()[:24]
    project_seed = str(arguments.get("project_root") or task_seed)
    project_digest = hashlib.sha256(project_seed.encode("utf-8")).hexdigest()[:16]
    action_kind = next(
        (
            marker
            for marker in ("submit", "observe", "collect", "parse", "qualify", "cancel")
            if marker in canonical_tool.lower()
        ),
        "prepare",
    )
    admitted_authorizations = (authority_receipt or {}).get("authorization_ticket_refs")
    admitted_authorization = (
        admitted_authorizations[0]
        if isinstance(admitted_authorizations, list) and admitted_authorizations
        else None
    )
    authorization_value = (
        arguments.get("authorization_ref")
        or arguments.get("authorization_ticket_id")
        or admitted_authorization
        or arguments.get("lease_id")
        or {
            "ref_id": f"authorization.pending.{project_digest}",
            "ref_type": "authorization_pending",
        }
    )
    input_value = arguments.get("input_refs") or [
        {"ref_id": f"input.{input_sha256[:24]}", "ref_type": "input_manifest"}
    ]
    return {
        "attempt_ref": f"attempt.auto.{attempt_digest}",
        "action_kind": action_kind,
        "authorization_ref": authorization_value,
        "input_refs": input_value,
        "input_sha256": input_sha256,
        "attempt_number": arguments.get("attempt_number", 1),
        "idempotency_key": str(
            arguments.get("idempotency_key") or f"attempt.auto.{attempt_digest}"
        ),
        "action_id": str(
            arguments.get("action_id") or f"attempt.auto.{attempt_digest}:{canonical_tool}"
        ),
    }


def _lifecycle_ref(value: object, *, default_type: str | None = None) -> DomainRef | None:
    if isinstance(value, DomainRef):
        return value
    if isinstance(value, str) and default_type and value.strip():
        return DomainRef(ref_id=value.strip(), ref_type=default_type)
    if isinstance(value, dict):
        ref_id = str(value.get("ref_id") or "").strip()
        ref_type = str(value.get("ref_type") or "").strip()
        if ref_id and ref_type:
            return DomainRef(ref_id=ref_id, ref_type=ref_type)
    return None


def _lifecycle_refs(value: object, *, default_type: str) -> tuple[DomainRef, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    refs: list[DomainRef] = []
    for item in value:
        ref = _lifecycle_ref(item, default_type=default_type)
        if ref is not None:
            refs.append(ref)
    return tuple(refs)


def _lifecycle_payload_sources(payload: object) -> tuple[JsonDict, ...]:
    if not isinstance(payload, dict):
        return ()
    nested = payload.get("result")
    if isinstance(nested, dict):
        return payload, nested
    return (payload,)


def _lifecycle_run_identity_sources(payload: object) -> tuple[JsonDict, ...]:
    sources = _lifecycle_payload_sources(payload)
    native_sources: list[JsonDict] = []
    for source in sources:
        value = source.get("runner_result")
        if value is None:
            continue
        result = RunnerSubmitResult.model_validate(value)
        handle = result.run_handle
        if handle is not None:
            native_sources.append({"run_id": handle.run_id, "scheduler_job_id": handle.external_id})
    return (*sources, *native_sources)


def _lifecycle_identity_ref(
    *,
    current_ref: DomainRef | None,
    binding: JsonDict,
    sources: tuple[JsonDict, ...],
    names: tuple[str, ...],
    ref_types: tuple[str, ...],
) -> DomainRef | None:
    ref = current_ref
    # Handler facts establish identity. Caller bindings can only assert it.
    for source in (*sources, binding):
        for name in names:
            value = source.get(name)
            if value is None:
                continue
            if isinstance(value, dict) and any(
                not isinstance(value.get(field), str) for field in ("ref_id", "ref_type")
            ):
                raise ValueError(f"execution lifecycle {name} is invalid")
            supplied = _lifecycle_ref(value, default_type=ref_types[0])
            if (
                supplied is None
                or not supplied.ref_id.strip()
                or supplied.ref_id != supplied.ref_id.strip()
                or supplied.ref_type not in ref_types
            ):
                raise ValueError(f"execution lifecycle {name} is invalid")
            if ref is not None and supplied.ref_id != ref.ref_id:
                raise ValueError(f"execution lifecycle {name} does not match prior reference")
            if ref is None:
                if source is binding:
                    raise ValueError(
                        f"execution lifecycle {name} cannot be issued by caller binding"
                    )
                ref = supplied
    return ref


def _lifecycle_payload_refs(
    payload: object,
    names: tuple[str, ...],
    *,
    default_type: str,
) -> tuple[DomainRef, ...]:
    for source in _lifecycle_payload_sources(payload):
        for name in names:
            refs = _lifecycle_refs(source.get(name), default_type=default_type)
            if refs:
                return refs
            if isinstance(source.get(name), str) and str(source[name]).strip():
                return (DomainRef(ref_id=str(source[name]).strip(), ref_type=default_type),)
    return ()


def _lifecycle_payload_execution_chain(payload: object) -> CanonicalExecutionChain | None:
    chain = None
    for source in _lifecycle_payload_sources(payload):
        value = source.get("canonical_execution_chain")
        if value is not None:
            supplied = CanonicalExecutionChain.model_validate(value)
            if chain is not None and supplied != chain:
                raise ValueError("execution lifecycle payload canonical chains do not match")
            chain = supplied
    return chain


def _lifecycle_bound_stage_ref(
    *,
    field_name: str,
    default_type: str,
    current_ref: DomainRef | None,
    binding: JsonDict,
    payload: object,
) -> DomainRef | None:
    ref = current_ref
    for source in (binding, *_lifecycle_payload_sources(payload)):
        value = source.get(field_name)
        if value is None:
            continue
        supplied = _lifecycle_ref(value, default_type=default_type)
        if supplied is None:
            raise ValueError(f"execution lifecycle {field_name} is invalid")
        if ref is not None and supplied != ref:
            raise ValueError(f"execution lifecycle {field_name} does not match prior reference")
        ref = supplied
    return ref


def _lifecycle_error_outcome(
    *,
    requested_tool: str,
    canonical_tool: str,
    compatibility_alias_used: bool,
    code: str,
    message: str,
    details: JsonDict,
    handler_executed: bool = False,
) -> JsonDict:
    return {
        "requested_tool": requested_tool,
        "canonical_tool": canonical_tool,
        "compatibility_alias_used": compatibility_alias_used,
        "handler_executed": handler_executed,
        "call_status": "error",
        "result_status": "failed",
        "payload": None,
        "error": canonical_mcp_error(code=code, message=message, details=details),
    }


def _handler_exception_details(exc: Exception, lifecycle_error: JsonDict | None) -> JsonDict:
    details: JsonDict = {"exception_type": type(exc).__name__}
    exception_code = getattr(exc, "code", None)
    if exception_code is not None:
        details["exception_code"] = exception_code
    if lifecycle_error is not None:
        details["execution_lifecycle"] = lifecycle_error
    return details


def _prepare_execution_lifecycle(
    *,
    resolver: object,
    task_authority: object,
    context: object,
    authority_receipt: JsonDict | None,
    binding: object,
    canonical_tool: str,
    read_only: bool = False,
) -> tuple[dict[str, object] | None, JsonDict | None]:
    if not isinstance(context, dict) or not isinstance(authority_receipt, dict):
        return None, {
            "code": "execution_lifecycle_authority_missing",
            "message": "Execution lifecycle binding requires a durable authority receipt.",
            "details": {"authority_readback_performed": False},
        }
    if not isinstance(binding, dict):
        return None, {
            "code": "execution_lifecycle_binding_required",
            "message": "Execution-facing MCP calls require an execution binding.",
            "details": {
                "required_fields": [
                    "attempt_ref",
                    "action_kind",
                    "authorization_ref",
                    "input_refs",
                    "input_sha256",
                ]
            },
        }
    required = (
        "attempt_ref",
        "action_kind",
        "authorization_ref",
        "input_refs",
        "input_sha256",
    )
    missing = [field for field in required if binding.get(field) in (None, "", [], ())]
    if missing:
        return None, {
            "code": "execution_lifecycle_binding_required",
            "message": "Execution-facing MCP calls require complete execution identity bindings.",
            "details": {"missing_fields": missing},
        }
    try:
        action_kind = ExecutionActionKind(str(binding["action_kind"]))
    except (TypeError, ValueError):
        return None, {
            "code": "execution_lifecycle_action_invalid",
            "message": "The execution binding contains an unsupported action kind.",
            "details": {"action_kind": binding.get("action_kind")},
        }
    attempt_ref = _lifecycle_ref(binding.get("attempt_ref"), default_type="execution_attempt")
    authorization_ref = _lifecycle_ref(
        binding.get("authorization_ref"), default_type="authorization_ticket"
    )
    input_refs = _lifecycle_refs(binding.get("input_refs"), default_type="input_manifest")
    input_sha256 = str(binding.get("input_sha256") or "").lower()
    input_hash_valid = bool(re.fullmatch(r"[0-9a-f]{64}", input_sha256))
    if attempt_ref is None or authorization_ref is None or not input_refs or not input_hash_valid:
        return None, {
            "code": "execution_lifecycle_binding_invalid",
            "message": "The execution binding contains malformed references or an input hash.",
            "details": {
                "attempt_ref_valid": attempt_ref is not None,
                "authorization_ref_valid": authorization_ref is not None,
                "input_refs_valid": bool(input_refs),
                "input_sha256_valid": input_hash_valid,
            },
        }
    task_ref_id = str(authority_receipt.get("task_ref_id") or "").strip()
    if not task_ref_id:
        return None, {
            "code": "execution_lifecycle_task_ref_missing",
            "message": "The durable authority receipt did not identify the admitted task.",
            "details": {"task_node_ref": context.get("task_node_ref")},
        }
    task_ref_type = str(authority_receipt.get("task_ref_type") or "calculation_task")
    task_graph_ref = _lifecycle_ref(context.get("task_graph_ref"), default_type="task_graph")
    task_node_ref = _lifecycle_ref(context.get("task_node_ref"), default_type="task_node")
    task_ref = DomainRef(ref_id=task_ref_id, ref_type=task_ref_type)
    decision_package_ref = _lifecycle_ref(
        context.get("research_decision_package_ref"),
        default_type="research_decision_package",
    )
    snapshot_ref = str(authority_receipt.get("state_center_snapshot_ref") or "").strip()
    snapshot_sha256 = str(authority_receipt.get("state_center_snapshot_sha256") or "").lower()
    if (
        task_graph_ref is None
        or task_node_ref is None
        or decision_package_ref is None
        or not snapshot_ref
    ):
        return None, {
            "code": "execution_lifecycle_authority_incomplete",
            "message": "The durable authority receipt is missing task or snapshot bindings.",
            "details": {
                "task_graph_ref": context.get("task_graph_ref"),
                "task_node_ref": context.get("task_node_ref"),
                "state_center_snapshot_ref": snapshot_ref,
            },
        }
    attempt_number = binding.get("attempt_number", 1)
    try:
        attempt_number = int(attempt_number)
    except (TypeError, ValueError):
        attempt_number = 0
    if attempt_number < 1:
        return None, {
            "code": "execution_lifecycle_attempt_number_invalid",
            "message": "The execution attempt number must be a positive integer.",
            "details": {"attempt_number": binding.get("attempt_number")},
        }
    base = {
        "attempt_ref": attempt_ref,
        "action_id": str(binding.get("action_id") or f"{attempt_ref.ref_id}:{canonical_tool}"),
        "attempt_number": attempt_number,
        "task_graph_ref": task_graph_ref,
        "task_node_ref": task_node_ref,
        "task_ref": task_ref,
        "decision_package_ref": decision_package_ref,
        "authority_snapshot_ref": snapshot_ref,
        "authority_snapshot_sha256": snapshot_sha256,
        "authorization_ref": authorization_ref,
        "input_refs": input_refs,
        "input_sha256": input_sha256,
        "idempotency_key": str(binding.get("idempotency_key") or attempt_ref.ref_id),
    }
    current = task_authority.read_execution_attempt(attempt_ref.ref_id)
    history = task_authority.read_execution_attempt_history(attempt_ref.ref_id)
    if current is None:
        if read_only:
            return None, {
                "code": "execution_lifecycle_preview_attempt_required",
                "message": "Canonical parser preview requires an existing execution attempt.",
                "details": {"attempt_ref": attempt_ref.ref_id, "execution_record_created": False},
            }
        prepared = ExecutionAttemptRecord.issue(
            **base,
            action_kind=ExecutionActionKind.PREPARE,
            action_name=f"{canonical_tool}:prepare",
            stage=ExecutionLifecycleStage.PREPARED,
        )
        receipt = task_authority.write_execution_attempt(prepared, expected_revision=0)
        if receipt.record is None:
            raise ValueError("execution lifecycle prepare write returned no record")
        current = prepared
        history = (*history, prepared)
    immutable_fields = (
        "attempt_ref",
        "attempt_number",
        "task_graph_ref",
        "task_node_ref",
        "task_ref",
        "decision_package_ref",
        "authority_snapshot_ref",
        "authority_snapshot_sha256",
        "authorization_ref",
        "input_refs",
        "input_sha256",
        "idempotency_key",
    )
    for field_name in immutable_fields:
        if getattr(current, field_name) != base[field_name]:
            return None, {
                "code": "execution_lifecycle_binding_drift",
                "message": "The execution binding does not match the persisted attempt identity.",
                "details": {"field": field_name, "attempt_ref": attempt_ref.ref_id},
            }
    target_stage = {
        ExecutionActionKind.PREPARE: ExecutionLifecycleStage.PREPARED,
        ExecutionActionKind.SUBMIT: ExecutionLifecycleStage.SUBMITTED,
        ExecutionActionKind.OBSERVE: ExecutionLifecycleStage.OBSERVED,
        ExecutionActionKind.COLLECT: ExecutionLifecycleStage.COLLECTED,
        ExecutionActionKind.PARSE: ExecutionLifecycleStage.PARSED,
        ExecutionActionKind.QUALIFY: ExecutionLifecycleStage.QUALIFIED,
        ExecutionActionKind.FAIL: ExecutionLifecycleStage.FAILED,
        ExecutionActionKind.CANCEL: ExecutionLifecycleStage.CANCELLED,
        ExecutionActionKind.BLOCK: ExecutionLifecycleStage.BLOCKED,
    }[action_kind]
    if (
        not lifecycle_transition_allowed(current.stage, target_stage)
        and current.stage != target_stage
    ):
        return None, {
            "code": "execution_lifecycle_transition_invalid",
            "message": "The MCP action is out of order for this execution attempt.",
            "details": {
                "current_stage": current.stage.value,
                "requested_stage": target_stage.value,
                "attempt_ref": attempt_ref.ref_id,
            },
        }
    return {
        "resolver": resolver,
        "task_authority": task_authority,
        "base": base,
        "binding": binding,
        "current": current,
        "history_revision": len(history),
        "action_kind": action_kind,
        "target_stage": target_stage,
        "canonical_tool": canonical_tool,
        "read_only": read_only,
    }, None


def _record_execution_lifecycle(
    state: dict[str, object],
    *,
    payload: object,
    failure_reason: str | None = None,
) -> JsonDict:
    current = state["current"]
    if not isinstance(current, ExecutionAttemptRecord):
        raise ValueError("execution lifecycle current record is missing")
    if state.get("read_only") is True:
        return {
            "status": (
                "idempotent_replay"
                if state.get("replay") is True and mcp_business_result_status(payload) == "ok"
                else "replay_rejected"
                if state.get("replay") is True
                else "preview"
            ),
            "revision": int(state["history_revision"]),
            "stage": current.stage.value,
            "attempt_ref": current.attempt_ref.ref_id,
            "task_node_ref": current.task_node_ref.ref_id,
            "execution_record_created": False,
        }
    binding = state["binding"]
    if not isinstance(binding, dict):
        raise ValueError("execution lifecycle binding is missing")
    action_kind = state["action_kind"]
    if not isinstance(action_kind, ExecutionActionKind):
        raise ValueError("execution lifecycle action kind is missing")
    result_status = mcp_business_result_status(payload) if failure_reason is None else "failed"
    if failure_reason is not None:
        actual_kind = ExecutionActionKind.FAIL
    elif result_status == "blocked":
        actual_kind = ExecutionActionKind.BLOCK
    elif result_status == "failed":
        actual_kind = ExecutionActionKind.FAIL
    else:
        actual_kind = action_kind
    target_stage = {
        ExecutionActionKind.PREPARE: ExecutionLifecycleStage.PREPARED,
        ExecutionActionKind.SUBMIT: ExecutionLifecycleStage.SUBMITTED,
        ExecutionActionKind.OBSERVE: ExecutionLifecycleStage.OBSERVED,
        ExecutionActionKind.COLLECT: ExecutionLifecycleStage.COLLECTED,
        ExecutionActionKind.PARSE: ExecutionLifecycleStage.PARSED,
        ExecutionActionKind.QUALIFY: ExecutionLifecycleStage.QUALIFIED,
        ExecutionActionKind.FAIL: ExecutionLifecycleStage.FAILED,
        ExecutionActionKind.CANCEL: ExecutionLifecycleStage.CANCELLED,
        ExecutionActionKind.BLOCK: ExecutionLifecycleStage.BLOCKED,
    }[actual_kind]
    if (
        not lifecycle_transition_allowed(current.stage, target_stage)
        and current.stage != target_stage
    ):
        raise ValueError(
            f"execution lifecycle transition is invalid: {current.stage.value} -> {target_stage.value}"
        )
    if actual_kind == ExecutionActionKind.PREPARE and current.stage == target_stage:
        return {
            "status": "idempotent_replay",
            "revision": int(state["history_revision"]),
            "stage": target_stage.value,
            "attempt_ref": current.attempt_ref.ref_id,
            "task_node_ref": current.task_node_ref.ref_id,
            "action_name": current.action_name,
        }
    identity_sources = _lifecycle_run_identity_sources(payload)
    run_ref = _lifecycle_identity_ref(
        current_ref=current.run_ref,
        binding=binding,
        sources=identity_sources,
        names=("run_ref", "run_id"),
        ref_types=("run", "run_handle"),
    )
    scheduler_job_ref = _lifecycle_identity_ref(
        current_ref=current.scheduler_job_ref,
        binding=binding,
        sources=identity_sources,
        names=("scheduler_job_ref", "job_id", "scheduler_job_id"),
        ref_types=("scheduler_job", "job"),
    )
    artifact_refs = current.artifact_refs
    if not artifact_refs:
        artifact_refs = _lifecycle_refs(binding.get("artifact_refs"), default_type="artifact")
    if not artifact_refs:
        artifact_refs = _lifecycle_payload_refs(
            payload, ("artifact_refs", "artifact_ids"), default_type="artifact"
        )
    collected_artifacts = current.collected_artifacts
    if binding.get("collected_artifacts") is not None:
        raise ValueError("execution lifecycle collection facts cannot come from caller binding")
    supplied_collections = []
    for source in _lifecycle_payload_sources(payload):
        if "collected_artifacts" not in source:
            continue
        values = source["collected_artifacts"]
        if not isinstance(values, list) or not values:
            raise ValueError("execution lifecycle collection facts must be a nonempty list")
        supplied_collections.append(
            tuple(CollectedArtifactIdentity.model_validate(value) for value in values)
        )
    if supplied_collections:
        if actual_kind is not ExecutionActionKind.COLLECT:
            raise ValueError(
                "execution lifecycle collection facts can only be issued by collection"
            )
        collected_artifacts = supplied_collections[0]
        if any(items != collected_artifacts for items in supplied_collections[1:]):
            raise ValueError("execution lifecycle collection facts conflict across results")
        if current.collected_artifacts and current.collected_artifacts != collected_artifacts:
            raise ValueError("execution lifecycle collection facts cannot drift")
        collection_refs = tuple(item.artifact_ref for item in collected_artifacts)
        collection_ids = sorted((ref.ref_type, ref.ref_id) for ref in collection_refs)
        if (
            artifact_refs
            and sorted((ref.ref_type, ref.ref_id) for ref in artifact_refs) != collection_ids
        ):
            raise ValueError("execution lifecycle artifact refs conflict with collection facts")
        for source in (binding, *_lifecycle_payload_sources(payload)):
            for name in ("artifact_refs", "artifact_ids"):
                if name not in source:
                    continue
                declared_values = source[name]
                if isinstance(declared_values, str):
                    declared_values = [declared_values]
                declared_refs = _lifecycle_refs(declared_values, default_type="artifact")
                if (
                    not isinstance(declared_values, (list, tuple))
                    or len(declared_refs) != len(declared_values)
                    or sorted((ref.ref_type, ref.ref_id) for ref in declared_refs) != collection_ids
                ):
                    raise ValueError(
                        "execution lifecycle artifact refs conflict with collection facts"
                    )
        artifact_refs = collection_refs
    parser_ref = _lifecycle_bound_stage_ref(
        field_name="parser_receipt_ref",
        default_type="parser_receipt",
        current_ref=current.parser_receipt_ref,
        binding=binding,
        payload=payload,
    )
    qualification_ref = _lifecycle_bound_stage_ref(
        field_name="qualification_result_ref",
        default_type="qualification_result",
        current_ref=current.qualification_result_ref,
        binding=binding,
        payload=payload,
    )
    supplied_chain = _lifecycle_payload_execution_chain(payload)
    current_chain = current.canonical_execution_chain
    if supplied_chain is not None:
        if parser_ref is not None and supplied_chain.parser_receipt_ref != parser_ref:
            raise ValueError("execution lifecycle parser ref does not match canonical chain")
        if (
            qualification_ref is not None
            and supplied_chain.qualification_result_ref != qualification_ref
        ):
            raise ValueError("execution lifecycle qualification ref does not match canonical chain")
        if current_chain is not None:
            try:
                expected_chain = current_chain.with_stage(
                    parser_receipt_ref=supplied_chain.parser_receipt_ref,
                    qualification_result_ref=supplied_chain.qualification_result_ref,
                )
            except ValueError as exc:
                raise ValueError(
                    "execution lifecycle canonical chain stage does not match prior record"
                ) from exc
            if supplied_chain != expected_chain:
                raise ValueError(
                    "execution lifecycle canonical execution identity does not match prior record"
                )
        canonical_chain = supplied_chain
        parser_ref = parser_ref or canonical_chain.parser_receipt_ref
        qualification_ref = qualification_ref or canonical_chain.qualification_result_ref
    elif current_chain is not None:
        canonical_chain = current_chain.with_stage(
            parser_receipt_ref=parser_ref,
            qualification_result_ref=qualification_ref,
        )
    else:
        canonical_chain = None
    if (
        target_stage
        in {
            ExecutionLifecycleStage.SUBMITTED,
            ExecutionLifecycleStage.OBSERVED,
            ExecutionLifecycleStage.COLLECTED,
            ExecutionLifecycleStage.PARSED,
            ExecutionLifecycleStage.QUALIFIED,
        }
        and run_ref is None
    ):
        raise ValueError("execution lifecycle result did not provide a run reference")
    if (
        target_stage
        in {
            ExecutionLifecycleStage.COLLECTED,
            ExecutionLifecycleStage.PARSED,
            ExecutionLifecycleStage.QUALIFIED,
        }
        and not artifact_refs
    ):
        raise ValueError("execution lifecycle result did not provide artifact references")
    if (
        target_stage in {ExecutionLifecycleStage.PARSED, ExecutionLifecycleStage.QUALIFIED}
        and parser_ref is None
    ):
        raise ValueError("execution lifecycle result did not provide a parser receipt reference")
    if target_stage == ExecutionLifecycleStage.QUALIFIED and qualification_ref is None:
        raise ValueError("execution lifecycle result did not provide a qualification reference")
    failure_ref = _lifecycle_ref(binding.get("failure_ref"), default_type="failure_event")
    failure_text = failure_reason or str(binding.get("failure_reason") or "").strip() or None
    if failure_text is None and actual_kind in {
        ExecutionActionKind.BLOCK,
        ExecutionActionKind.FAIL,
    }:
        result_payloads = [payload]
        if isinstance(payload, dict) and isinstance(payload.get("result"), dict):
            result_payloads.append(payload["result"])
        reasons = []
        for result_payload in result_payloads:
            if not isinstance(result_payload, dict):
                continue
            reason = result_payload.get("failure_reason")
            if isinstance(reason, str) and reason.strip():
                reasons.append(reason.strip())
            blockers = result_payload.get("blockers")
            if isinstance(blockers, list):
                reasons.extend(
                    item.strip() for item in blockers if isinstance(item, str) and item.strip()
                )
        failure_text = "; ".join(dict.fromkeys(reasons)) or (
            f"MCP handler reported a {result_status} result."
        )
    record_values: dict[str, object] = {
        **state["base"],
        "action_kind": actual_kind,
        "action_name": str(state["canonical_tool"]),
        "previous_stage": current.stage,
        "stage": target_stage,
        "run_ref": run_ref,
        "scheduler_job_ref": scheduler_job_ref,
        "artifact_refs": artifact_refs,
        "collected_artifacts": collected_artifacts,
        "canonical_execution_context": current.canonical_execution_context,
        "parser_receipt_ref": parser_ref,
        "qualification_result_ref": qualification_ref,
        "canonical_execution_chain": canonical_chain,
        "failure_ref": failure_ref,
        "failure_reason": failure_text,
    }
    if current.stage == target_stage:
        record_values["contract_version"] = current.contract_version
        record_values["previous_stage"] = current.previous_stage
        record_values["recorded_at"] = current.recorded_at
    record = ExecutionAttemptRecord.issue(**record_values)
    if current.stage == target_stage:
        if record != current:
            raise ValueError("execution lifecycle replay does not match prior record")
        return {
            "status": "idempotent_replay",
            "revision": int(state["history_revision"]),
            "stage": target_stage.value,
            "attempt_ref": current.attempt_ref.ref_id,
            "task_node_ref": current.task_node_ref.ref_id,
            "action_name": current.action_name,
        }
    task_authority = state["task_authority"]
    receipt = task_authority.write_execution_attempt(
        record,
        expected_revision=int(state["history_revision"]),
    )
    if receipt.record is None:
        raise ValueError("execution lifecycle write returned no record")
    return {
        "status": receipt.status.value,
        "revision": receipt.current_revision,
        "stage": target_stage.value,
        "attempt_ref": record.attempt_ref.ref_id,
        "task_node_ref": record.task_node_ref.ref_id,
        "action_name": record.action_name,
    }


def invoke_mcp_tool(
    server: str,
    requested_tool: str,
    tools: dict[str, ToolSpec],
    arguments: JsonDict,
    execution_mode: ExecutionMode | str | None = None,
    execution_binding: JsonDict | None = None,
) -> JsonDict:
    canonical_tool = normalize_tool_call_name(server, requested_tool, tools)
    if canonical_tool not in tools:
        return {
            "requested_tool": requested_tool,
            "canonical_tool": None,
            "compatibility_alias_used": False,
            "handler_executed": False,
            "call_status": "error",
            "result_status": "failed",
            "payload": None,
            "error": canonical_mcp_error(
                code="unknown_tool",
                message="The requested MCP tool is not available on this server.",
                details={"available_tools": sorted(tools)},
            ),
        }
    tool = tools[canonical_tool]
    canonical_collection = (
        canonical_tool == "chem_compute_real_run_collect"
        and arguments.get("collector") == "canonical_local"
    )
    canonical_source_tool = canonical_collection or (
        canonical_tool in {"chem_compute_real_run_parse", "chem_compute_real_run_qualify"}
        and arguments.get("parser") == "canonical"
    )
    canonical_source_preview = canonical_source_tool and (
        arguments.get("execute") is False
        or (
            canonical_collection
            and (arguments.get("execute") is not True or arguments.get("dry_run") is True)
        )
    )
    try:
        execution_mode = normalize_execution_mode(
            arguments.get("execution_mode"), default=execution_mode or configured_execution_mode()
        )
    except (TypeError, ValueError) as exc:
        return {
            "requested_tool": requested_tool,
            "canonical_tool": canonical_tool,
            "compatibility_alias_used": requested_tool != canonical_tool,
            "handler_executed": False,
            "call_status": "error",
            "result_status": "failed",
            "payload": None,
            "error": canonical_mcp_error(
                code="invalid_execution_mode",
                message=str(exc),
                details={"allowed_modes": [item.value for item in ExecutionMode]},
            ),
        }
    effective_decision_context = arguments.get("decision_context")
    if effective_decision_context is None:
        effective_decision_context = active_decision_context()
    validation_arguments = dict(arguments)
    if execution_mode is not ExecutionMode.CONTROLLED and "decision_context" not in (
        tool.input_schema.get("properties") or {}
    ):
        validation_arguments.pop("decision_context", None)
    validation_arguments.pop("execution_mode", None)
    validation_schema = (
        tool.input_schema
        if internal_execution_scope_active()
        else mcp_tool_input_schema(
            server, tool, mode=execution_mode, arguments=validation_arguments
        )
    )
    # Inherited authority stays process-local for tools whose public schema
    # does not accept it. Controlled execution schemas still require it.
    if (
        execution_mode is ExecutionMode.CONTROLLED
        and not internal_execution_scope_active()
        and effective_decision_context is not None
        and "decision_context" not in validation_arguments
        and "decision_context" in (validation_schema.get("properties") or {})
    ):
        validation_arguments["decision_context"] = effective_decision_context
    schema_errors = validate_mcp_arguments(
        validation_schema,
        validation_arguments,
    )
    if schema_errors:
        return {
            "requested_tool": requested_tool,
            "canonical_tool": canonical_tool,
            "compatibility_alias_used": requested_tool != canonical_tool,
            "handler_executed": False,
            "call_status": "error",
            "result_status": "failed",
            "payload": None,
            "error": canonical_mcp_error(
                code="schema_validation_failed",
                message="The MCP tool arguments do not match the published input schema.",
                details={"schema_errors": schema_errors},
                expected_fields=mcp_expected_fields(tool.input_schema),
            ),
        }
    authority_receipt = active_decision_authority_receipt()
    if (
        execution_authority_required(
            server=server,
            tool=canonical_tool,
            arguments=arguments,
            mode=execution_mode,
        )
        and not internal_execution_scope_active()
    ):
        _ensure_controlled_authority(execution_mode, effective_decision_context)
        if active_decision_context() != effective_decision_context or authority_receipt is None:
            authority_receipt = readback_decision_authority(effective_decision_context)
        error = _authority_error_with_diagnostics(
            authority_error(
                effective_decision_context,
                require_readback=True,
                readback=authority_receipt,
            )
        )
        if error is not None:
            return {
                "requested_tool": requested_tool,
                "canonical_tool": canonical_tool,
                "compatibility_alias_used": requested_tool != canonical_tool,
                "handler_executed": False,
                "call_status": "error",
                "result_status": "failed",
                "payload": None,
                "error": error,
            }
    lifecycle_state: dict[str, object] | None = None
    lifecycle_required = not internal_execution_scope_active() and execution_authority_required(
        server=server,
        tool=canonical_tool,
        arguments=arguments,
        mode=execution_mode,
    )
    execution_binding_generated = False
    if lifecycle_required and execution_binding is None:
        execution_binding = _auto_execution_binding(
            arguments=arguments,
            context=effective_decision_context,
            authority_receipt=authority_receipt,
            canonical_tool=canonical_tool,
        )
        execution_binding_generated = True
    lifecycle_authority = _execution_lifecycle_authority() if lifecycle_required else None
    if lifecycle_required and lifecycle_authority is None:
        return _lifecycle_error_outcome(
            requested_tool=requested_tool,
            canonical_tool=canonical_tool,
            compatibility_alias_used=requested_tool != canonical_tool,
            code="execution_lifecycle_authority_unavailable",
            message="Execution-facing MCP calls require persistent execution-record storage.",
            details={
                "persistent_execution_record_available": False,
                "authority_configuration": authority_configuration_status(),
            },
        )
    if lifecycle_authority is not None:
        lifecycle_resolver, lifecycle_task_authority = lifecycle_authority
        try:
            lifecycle_state, lifecycle_error = _prepare_execution_lifecycle(
                resolver=lifecycle_resolver,
                task_authority=lifecycle_task_authority,
                context=effective_decision_context,
                authority_receipt=authority_receipt,
                binding=execution_binding,
                canonical_tool=canonical_tool,
                read_only=canonical_source_preview,
            )
        except Exception as exc:
            return _lifecycle_error_outcome(
                requested_tool=requested_tool,
                canonical_tool=canonical_tool,
                compatibility_alias_used=requested_tool != canonical_tool,
                code="execution_lifecycle_prepare_failed",
                message="The execution lifecycle could not be prepared before the handler ran.",
                details={
                    "exception_type": type(exc).__name__,
                    "exception_message": str(exc),
                    "execution_binding_generated": execution_binding_generated,
                },
            )
        if lifecycle_error is not None:
            return _lifecycle_error_outcome(
                requested_tool=requested_tool,
                canonical_tool=canonical_tool,
                compatibility_alias_used=requested_tool != canonical_tool,
                code=str(lifecycle_error.get("code") or "execution_lifecycle_prepare_failed"),
                message=str(
                    lifecycle_error.get("message") or "Execution lifecycle preparation failed."
                ),
                details={
                    **dict(lifecycle_error.get("details") or {}),
                    "execution_binding_generated": execution_binding_generated,
                },
            )
        if (
            lifecycle_state is not None
            and canonical_source_tool
            and not canonical_source_preview
            and lifecycle_state["current"].stage == lifecycle_state["target_stage"]
        ):
            lifecycle_state["read_only"] = True
            lifecycle_state["replay"] = True
    try:
        with (
            execution_mode_scope(execution_mode),
            decision_authority_scope(effective_decision_context, authority_receipt),
            execution_attempt_scope(
                lifecycle_state["current"]
                if lifecycle_state is not None
                else active_execution_attempt()
                if internal_execution_scope_active()
                else None
            ),
            project_authorization_scope(optional_string(arguments.get("project_root"))),
        ):
            handler_arguments = dict(arguments)
            if internal_execution_scope_active():
                handler_arguments.pop("execution_mode", None)
            # This fixed adapter consumes an already transferred result. Its
            # output_path is an input and its handler checks project confinement
            # before reading either file. MCP annotations are not an exemption.
            reads_existing_output = canonical_tool == "vasp_modeling_import_remote_mlip_relaxation"
            output_block = (
                local_output_block(canonical_tool, handler_arguments)
                if execution_mode is not ExecutionMode.CONTROLLED and not reads_existing_output
                else None
            )
            try:
                payload = (
                    output_block
                    if output_block is not None
                    else tool.handler(handler_arguments)
                    if reads_existing_output
                    else call_with_output_guard(tool.handler, handler_arguments)
                )
            except FileExistsError:
                payload = {
                    "status": "BLOCK",
                    "blockers": ["local_output_exists"],
                    "message": "输出已存在, 请使用新路径。原文件已保留。",
                }
    except AuthorizationTicketRootPolicyError as exc:
        error = authorization_root_error_payload(exc)
        lifecycle_error: JsonDict | None = None
        if lifecycle_state is not None:
            try:
                lifecycle_error = _record_execution_lifecycle(
                    lifecycle_state,
                    payload={"status": "failed"},
                    failure_reason=type(exc).__name__,
                )
            except Exception as lifecycle_exc:
                lifecycle_error = {
                    "status": "persistence_failed",
                    "exception_type": type(lifecycle_exc).__name__,
                }
        error["details"] = {
            **dict(error.get("details") or {}),
            **_handler_exception_details(exc, lifecycle_error),
        }
        return {
            "requested_tool": requested_tool,
            "canonical_tool": canonical_tool,
            "compatibility_alias_used": requested_tool != canonical_tool,
            "handler_executed": True,
            "call_status": "error",
            "result_status": "failed",
            "payload": None,
            "error": error,
        }
    except Exception as exc:
        if getattr(exc, "code", None):
            error = authorization_root_error_payload(exc, arguments)  # type: ignore[arg-type]
            lifecycle_error: JsonDict | None = None
            if lifecycle_state is not None:
                try:
                    lifecycle_error = _record_execution_lifecycle(
                        lifecycle_state,
                        payload={"status": "failed"},
                        failure_reason=type(exc).__name__,
                    )
                except Exception as lifecycle_exc:
                    lifecycle_error = {
                        "status": "persistence_failed",
                        "exception_type": type(lifecycle_exc).__name__,
                    }
            error["details"] = {
                **dict(error.get("details") or {}),
                **_handler_exception_details(exc, lifecycle_error),
            }
            return {
                "requested_tool": requested_tool,
                "canonical_tool": canonical_tool,
                "compatibility_alias_used": requested_tool != canonical_tool,
                "handler_executed": True,
                "call_status": "error",
                "result_status": "failed",
                "payload": None,
                "error": error,
            }
        lifecycle_error: JsonDict | None = None
        if lifecycle_state is not None:
            try:
                lifecycle_error = _record_execution_lifecycle(
                    lifecycle_state,
                    payload={"status": "failed"},
                    failure_reason=type(exc).__name__,
                )
            except Exception as lifecycle_exc:
                lifecycle_error = {
                    "status": "persistence_failed",
                    "exception_type": type(lifecycle_exc).__name__,
                }
        return {
            "requested_tool": requested_tool,
            "canonical_tool": canonical_tool,
            "compatibility_alias_used": requested_tool != canonical_tool,
            "handler_executed": True,
            "call_status": "error",
            "result_status": "failed",
            "payload": None,
            "error": canonical_mcp_error(
                code="handler_exception",
                message="The MCP tool handler raised an exception.",
                details=_handler_exception_details(exc, lifecycle_error),
            ),
        }
    if not isinstance(payload, dict):
        payload = {"status": "ok", "result": payload}
    if lifecycle_state is not None:
        try:
            lifecycle_receipt = _record_execution_lifecycle(lifecycle_state, payload=payload)
        except Exception as exc:
            return _lifecycle_error_outcome(
                requested_tool=requested_tool,
                canonical_tool=canonical_tool,
                compatibility_alias_used=requested_tool != canonical_tool,
                code="execution_lifecycle_persist_failed",
                message="The handler ran, but its execution lifecycle could not be persisted.",
                details={
                    "handler_executed": True,
                    "exception_type": type(exc).__name__,
                    "side_effects_may_have_occurred": True,
                    "execution_binding_generated": execution_binding_generated,
                },
                handler_executed=True,
            )
        payload = {**payload, "execution_lifecycle": lifecycle_receipt}
    return {
        "requested_tool": requested_tool,
        "canonical_tool": canonical_tool,
        "compatibility_alias_used": requested_tool != canonical_tool,
        "handler_executed": True,
        "call_status": "ok",
        "result_status": mcp_business_result_status(payload),
        "payload": payload,
        "error": None,
        "execution_binding_generated": execution_binding_generated,
    }


def mcp_invocation_envelope(
    outcome: JsonDict,
    *,
    server: str | None = None,
    requested_server: str | None = None,
    server_alias_used: str | None = None,
    execution_mode: str | None = None,
    run_id: str | None = None,
) -> JsonDict:
    call_status = str(outcome["call_status"])
    result_status = str(outcome["result_status"])
    if call_status == "error":
        status = "error"
    elif result_status in {"partial", "blocked", "failed"}:
        status = result_status
    else:
        status = "ok"
    envelope: JsonDict = {
        "contract_version": "chem.mcp.invocation.v1",
        "status": status,
        "requested_tool": outcome["requested_tool"],
        "canonical_tool": outcome["canonical_tool"],
        "compatibility_alias_used": outcome["compatibility_alias_used"],
        "handler_executed": outcome["handler_executed"],
        "call_status": call_status,
        "result_status": result_status,
        "result": outcome["payload"] if call_status == "ok" else None,
        "error": outcome["error"],
        "can_promote_to_success": False,
    }
    payload = outcome.get("payload") if call_status == "ok" else None
    envelope["stage_response"] = stage_response_projection(payload)
    envelope["execution_mode"] = execution_mode or outcome.get("execution_mode")
    envelope["run_id"] = run_id or outcome.get("run_id") or f"run.{uuid.uuid4().hex[:16]}"
    if server is not None:
        envelope.update(
            {
                "requested_server": requested_server,
                "server": server,
                "server_alias_used": server_alias_used,
            }
        )
    return envelope


def mcp_error_call_result(outcome: JsonDict) -> mcp_types.CallToolResult:
    payload = mcp_invocation_envelope(outcome)
    return mcp_types.CallToolResult(
        content=[
            mcp_types.TextContent(
                type="text",
                text=json.dumps(payload, ensure_ascii=False, sort_keys=True),
            )
        ],
        structuredContent=payload,
        isError=True,
    )


def mcp_success_call_result(payload: JsonDict) -> mcp_types.CallToolResult:
    structured_content = dict(payload)
    stage_fields = {
        "stage_response",
        "source_mode",
        "execution_requested",
        "execution_performed",
        "files_written",
        "process_started",
        "scheduler_accepted",
        "execution_completed",
        "output_collected",
        "output_parsed",
        "integrity_passed",
        "scientific_qualification_passed",
        "evidence_recorded",
        "claim_release_allowed",
    }
    if stage_fields.intersection(structured_content):
        structured_content["stage_response"] = stage_response_projection(structured_content)
    rich_content = structured_content.pop("__mcp_content__", ())
    nested_result = structured_content.get("result")
    if isinstance(nested_result, dict) and "__mcp_content__" in nested_result:
        nested_result = dict(nested_result)
        nested_rich_content = nested_result.pop("__mcp_content__")
        structured_content["result"] = nested_result
        rich_content = (*rich_content, *nested_rich_content)
    content: list[mcp_types.TextContent | mcp_types.ImageContent] = [
        mcp_types.TextContent(
            type="text",
            text=json.dumps(structured_content, ensure_ascii=False, sort_keys=True),
        )
    ]
    for item in rich_content:
        if not isinstance(item, dict):
            raise TypeError("MCP rich content items must be objects")
        content_type = item.get("type")
        if content_type == "text":
            content.append(mcp_types.TextContent.model_validate(item))
        elif content_type == "image":
            content.append(mcp_types.ImageContent.model_validate(item))
        else:
            raise ValueError(f"unsupported MCP rich content type: {content_type!r}")
    return mcp_types.CallToolResult(
        content=content,
        structuredContent=structured_content,
        isError=False,
    )


def stage_response_projection(payload: object) -> JsonDict:
    """Attach the shared conservative stage fields to an MCP payload."""
    return stage_response_from_payload(payload)


def validate_mcp_arguments(schema: JsonDict, value: Any, *, path: str = "arguments") -> list[str]:
    validator = jsonschema.Draft202012Validator(schema)
    formatted: list[str] = []
    for error in sorted(
        validator.iter_errors(value),
        key=lambda item: tuple(str(part) for part in item.absolute_path),
    ):
        location = path
        for part in error.absolute_path:
            location += f"[{part}]" if isinstance(part, int) else f".{part}"
        if error.validator == "required" and isinstance(error.instance, dict):
            for field in error.validator_value:
                if field not in error.instance:
                    formatted.append(f"{location}.{field} is required")
            continue
        if error.validator == "additionalProperties" and isinstance(error.instance, dict):
            properties = error.schema.get("properties") or {}
            for field in sorted(set(error.instance) - set(properties)):
                formatted.append(f"{location}.{field} is not allowed")
            continue
        formatted.append(f"{location}: {error.message}")
    return formatted


# Daily profile: the small set Codex needs to prepare, submit, observe, collect and
# analyze one calculation. Everything else stays reachable via chem_compute_call_tool
# (e.g. authorization_create_project_lease on the "authorization" server).
DAILY_COMPUTE_TOOL_NAMES = frozenset(
    {
        "chem_compute_list_servers",
        "chem_compute_list_tools",
        "chem_compute_call_tool",
        "chem_compute_project_prepare",
        "chem_compute_project_structure_screen",
        "chem_compute_project_submit",
        "chem_compute_project_status",
        "chem_compute_project_collect",
        "chem_compute_project_analyze",
        "chem_compute_project_cancel",
        "chem_compute_project_tasks",
        "chem_compute_research_orchestrate",
        "chem_compute_background_monitor",
    }
)


def compute_tool_profile() -> str:
    profile = (os.environ.get("CHEM_COMPUTE_TOOL_PROFILE") or "full").strip().lower()
    return profile if profile in {"full", "daily"} else "full"


def build_tools(server: str) -> dict[str, ToolSpec]:
    if server == "compute":
        tools = {tool.name: tool for tool in compute_router_tools()}
        if compute_tool_profile() == "daily":
            tools = {name: tool for name, tool in tools.items() if name in DAILY_COMPUTE_TOOL_NAMES}
        return tools
    if server == "design-kb":
        return {tool.name: tool for tool in design_kb_tools()}
    if server == "legacy-reuse":
        return {tool.name: tool for tool in legacy_reuse_tools()}
    if server == "local-runtime":
        return {tool.name: tool for tool in local_runtime_tools()}
    if server == "wsl-runtime":
        return {tool.name: tool for tool in wsl_runtime_tools()}
    if server == "remote-cluster":
        return {tool.name: tool for tool in remote_cluster_tools()}
    if server == "remote-transfer":
        return {tool.name: tool for tool in remote_transfer_tools()}
    if server == "vaspkit-vtst":
        return {tool.name: tool for tool in vaspkit_vtst_tools()}
    if server in SERVER_MODULES:
        return {tool.name: tool for tool in load_server_module_tools(server)}
    raise ValueError(f"unknown server: {server}")


def mcp_invocation_output_schema() -> JsonDict:
    stage_properties = {
        "stage_response_version": {"type": "string"},
        "stage": {"type": "string"},
        "source_mode": {"type": "string"},
        "backend": {"type": ["string", "null"]},
        **{
            key: {"type": "boolean"}
            for key in (
                "execution_requested",
                "execution_performed",
                "files_written",
                "process_started",
                "scheduler_accepted",
                "execution_completed",
                "output_collected",
                "output_parsed",
                "integrity_passed",
                "scientific_qualification_passed",
                "evidence_recorded",
                "claim_release_allowed",
            )
        },
        "qualification_ceiling": {"type": "string"},
        "blockers": {"type": "array", "items": {"type": "string"}},
        **{
            key: {"type": ["string", "null"]}
            for key in ("run_id", "attempt_id", "input_hash", "output_hash")
        },
    }
    stage_required = list(stage_properties)
    return object_schema(
        {
            "stage_response": {
                "type": "object",
                "properties": stage_properties,
                "required": stage_required,
            },
            "contract_version": {"type": "string", "const": "chem.mcp.invocation.v1"},
            "status": {
                "type": "string",
                "enum": ["ok", "partial", "blocked", "failed", "error"],
            },
            "requested_server": {"type": ["string", "null"]},
            "server": {"type": "string"},
            "server_alias_used": {"type": ["string", "null"]},
            "requested_tool": {"type": "string"},
            "canonical_tool": {"type": ["string", "null"]},
            "compatibility_alias_used": {"type": "boolean"},
            "handler_executed": {"type": "boolean"},
            "call_status": {"type": "string", "enum": ["ok", "error"]},
            "result_status": {
                "type": "string",
                "enum": ["ok", "partial", "blocked", "failed", "unknown"],
            },
            "result": {"type": ["object", "null"]},
            "error": {"type": ["object", "null"]},
            "execution_mode": {"type": ["string", "null"]},
            "run_id": {"type": "string"},
            "can_promote_to_success": {"type": "boolean", "const": False},
        },
        required=[
            "contract_version",
            "status",
            "requested_server",
            "server",
            "server_alias_used",
            "requested_tool",
            "canonical_tool",
            "compatibility_alias_used",
            "handler_executed",
            "call_status",
            "result_status",
            "result",
            "error",
            "execution_mode",
            "run_id",
            "can_promote_to_success",
            "stage_response",
        ],
    )


def mcp_discovery_output_schema() -> JsonDict:
    return object_schema(
        {
            "contract_version": {"type": "string", "const": "chem.mcp.discovery.v1"},
            "status": {"type": "string", "enum": ["ok", "error"]},
            "requested_server": {"type": ["string", "null"]},
            "server": {"type": "string"},
            "server_alias_used": {"type": ["string", "null"]},
            "tool_count": {"type": "integer", "minimum": 0},
            "tools": {"type": "array", "items": {"type": "object"}},
            "execution_mode": {"type": ["string", "null"]},
            "error": {"type": ["object", "null"]},
            "can_promote_to_success": {"type": "boolean", "const": False},
        },
        required=[
            "contract_version",
            "status",
            "requested_server",
            "server",
            "server_alias_used",
            "tool_count",
            "tools",
            "execution_mode",
            "error",
            "can_promote_to_success",
        ],
    )


def project_facade_output_schema() -> JsonDict:
    """Describe the stable user-facing fields shared by project facades."""

    return passthrough_object_schema(
        {
            "contract_version": {
                "type": "string",
                "const": PROJECT_FACADE_CONTRACT_VERSION,
            },
            "status": {"type": "string"},
            "action": {
                "type": "string",
                "enum": ["prepare", "status", "submit", "collect", "analyze"],
            },
            "project_root": {"type": ["string", "null"]},
            "task_id": {"type": ["string", "null"]},
            "engine": {"type": "string"},
            "backend": {"type": ["string", "null"]},
            "workdir": {"type": ["string", "null"]},
            "execution_mode": {
                "type": "string",
                "enum": [item.value for item in ExecutionMode],
            },
            "run_id": {"type": "string"},
            "execution_allowed": {"type": "boolean"},
            "execute_requested": {"type": "boolean"},
            "execution_performed": {"type": "boolean"},
            "files_written": {"type": "boolean"},
            "source_mode": {"type": "string"},
            "input_hash": {"type": "string"},
            "quality_status": {"type": "string"},
            "input_identity": {"type": "object"},
            "scientific_warnings": {"type": "array", "items": {"type": "string"}},
            "evidence_level": {"type": "string"},
            "blockers": {"type": "array", "items": {"type": "string"}},
            "next_step": {"type": "string"},
            "details": {"type": "object"},
            "side_effects_executed": {"type": "boolean"},
            "mutating_side_effects_executed": {"type": "boolean"},
            "can_promote_to_success": {"type": "boolean", "const": False},
        },
        required=[
            "contract_version",
            "status",
            "action",
            "execution_mode",
            "run_id",
            "execution_allowed",
            "execute_requested",
            "can_promote_to_success",
        ],
    )


def compute_router_tools() -> list[ToolSpec]:
    from chem_compute_vasp.modeling import StructureScreeningRequest
    from servers.vasp_submission_outputs import SubmissionOutputsRequest

    native_output_schema = SubmissionOutputsRequest.model_json_schema()
    native_output_definitions = native_output_schema.pop("$defs", {})
    project_source_attestation_schema = remote_collection_source_attestation_schema()
    project_source_attestation_definitions = project_source_attestation_schema.pop("$defs", {})
    source_attestation_schema = remote_collection_source_attestation_schema()
    source_attestation_definitions = source_attestation_schema.pop("$defs", {})
    return [
        ToolSpec(
            name="chem_compute_list_servers",
            description=(
                "List all Chem Compute MCP domain servers available through the lightweight "
                "compute router."
            ),
            input_schema=object_schema({}),
            handler=chem_compute_list_servers,
        ),
        ToolSpec(
            name="chem_compute_authority_status",
            description=(
                "Read the current project authorization setup. This is read-only and reports "
                "the safe project/evidence/database paths and a next-step diagnosis when "
                "persistent authority is unavailable."
            ),
            input_schema=object_schema({}),
            handler=chem_compute_authority_status,
            annotations={
                "title": "Check project authorization setup",
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="chem_compute_list_tools",
            description=(
                "List tools for one Chem Compute MCP domain server without requiring Codex to "
                "index every domain tool at startup. Use this router to discover VASP and "
                "remote-cluster safety-chain tools such as remote_slurm_queue, "
                "remote_node_status, remote_vasp_progress, classify_vasp_campaign, "
                "vasp_validate_input_set, preflight_vasp_submission_strategy, "
                "remote_submit_canonical_vasp_task, remote_submit_gaussian_slurm, "
                "remote_job_detail, gaussian_audit_modredundant, and "
                "gaussian_parse_log_summary."
            ),
            input_schema=object_schema(
                {
                    "server": {"type": "string"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                },
                required=["server"],
            ),
            handler=chem_compute_list_tools,
            output_schema=mcp_discovery_output_schema(),
            annotations={
                "title": "List Chem Compute MCP tools",
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
            examples=({"server": "remote-cluster"},),
        ),
        ToolSpec(
            name="chem_compute_call_tool",
            description=(
                "Call one tool on any Chem Compute MCP domain server through a stable router. "
                "The target tool keeps its original side-effect and authorization behavior. "
                "Use for remote_slurm_queue, remote_node_status, remote_vasp_progress, "
                "classify_vasp_campaign, vasp_validate_input_set, "
                "preflight_vasp_submission_strategy, remote_submit_canonical_vasp_task, "
                "remote_submit_gaussian_slurm, remote_job_detail, "
                "gaussian_audit_modredundant, gaussian_parse_log_summary, and related "
                "Chem Compute VASP/Gaussian safe-submit tools."
            ),
            input_schema=object_schema(
                {
                    "server": {"type": "string"},
                    "tool": {"type": "string"},
                    "arguments": {"type": "object"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                    "decision_context": {"type": "object"},
                    "execution_binding": {
                        "type": "object",
                        "properties": {
                            "attempt_ref": {"type": "string"},
                            "action_id": {"type": "string"},
                            "action_kind": {
                                "type": "string",
                                "enum": [item.value for item in ExecutionActionKind],
                            },
                            "attempt_number": {"type": "integer", "minimum": 1},
                            "authorization_ref": {
                                "type": "object",
                                "properties": {
                                    "ref_id": {"type": "string"},
                                    "ref_type": {"type": "string"},
                                },
                                "required": ["ref_id", "ref_type"],
                                "additionalProperties": False,
                            },
                            "input_refs": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "ref_id": {"type": "string"},
                                        "ref_type": {"type": "string"},
                                    },
                                    "required": ["ref_id", "ref_type"],
                                    "additionalProperties": False,
                                },
                                "minItems": 1,
                            },
                            "input_sha256": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
                            "idempotency_key": {"type": "string"},
                            "run_ref": {"type": "object"},
                            "scheduler_job_ref": {"type": "object"},
                            "artifact_refs": {"type": "array"},
                            "parser_receipt_ref": {"type": "object"},
                            "qualification_result_ref": {"type": "object"},
                            "failure_ref": {"type": "object"},
                            "failure_reason": {"type": "string"},
                        },
                        "required": [
                            "attempt_ref",
                            "action_kind",
                            "authorization_ref",
                            "input_refs",
                            "input_sha256",
                        ],
                        "additionalProperties": False,
                    },
                },
                required=["server", "tool"],
            ),
            handler=chem_compute_call_tool,
            output_schema=mcp_invocation_output_schema(),
            examples=(
                {
                    "server": "remote-cluster",
                    "tool": "remote_targets",
                    "arguments": {},
                },
            ),
        ),
        *project_task_tools(
            run_remote_process,
            facade={
                "prepare": chem_compute_project_prepare,
                "submit": chem_compute_project_submit,
                "collect": chem_compute_project_collect,
            },
        ),
        *background_monitor_tools(),
        ToolSpec(
            name="chem_compute_project_prepare",
            description=(
                "Prepare one task inside an explicitly named project. This is a compact "
                "user-facing facade over the existing engine preflight handlers; it does not "
                "submit jobs and does not accept internal execution-binding fields. For daily "
                "remote VASP preparation without a local POTCAR, it can stage the other inputs "
                "and generate and verify POTCAR remotely with the configured VASPKIT profile; "
                "only redacted integrity metadata is returned. Controlled execution remains "
                "blocked until its bundle gate can bind that remote POTCAR."
            ),
            input_schema=object_schema(
                {
                    "run_id": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "project_root": {"type": "string", "minLength": 1},
                    "task_id": {"type": "string", "minLength": 1},
                    "engine": {"type": "string", "minLength": 1},
                    "task_family": {"type": "string"},
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "structure_path": {"type": "string"},
                    "local_bundle_dir": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "input_file": {"type": "string"},
                    "mpi_library": {"type": "string"},
                    "mpi_type": {"type": "string"},
                    "launcher": {"type": "string", "enum": ["srun", "mpirun"]},
                    "remote_input_sources": {"type": "object"},
                    "scientific_spec": {
                        "type": "object",
                        "description": "Gaussian molecular preparation requires explicit route or method+basis, integer charge/multiplicity; freq/opt_freq also explicit temperature (K) and pressure (atm), or declared in route. Optional extra_route/title/checkpoint. No scientific settings are inferred.",
                    },
                    "tpr_path": {"type": "string"},
                    "deffnm": {"type": "string"},
                    "job_name": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "campaign_root": {"type": "string"},
                    "parameters": {"type": "object"},
                    "resources": {"type": "object"},
                    "input_bundle_arguments": {
                        "type": "object",
                        "description": "For daily remote Gaussian: exactly one molecular source, smiles or a readable structure_path (plain XYZ in Angstrom, single 3D MOL/SDF); the source may be outside project_root and is read-only, while generated inputs stay in the project. Renders and stages a new input before preflight; existing remote gjf/com remains supported when absent. For VASP: input bundle compiler options; read-only POSCAR sources may be outside project_root, while generated inputs stay in the project. Remote daily preparation may defer licensed POTCAR to configured remote VASPKIT, returning only its hash, size, and safe order verification.",
                    },
                    "materialize_arguments": {"type": "object"},
                    "system_asset_ref": {"type": "string"},
                    "topology_ref": {"type": "string"},
                    "coordinate_ref": {"type": "string"},
                    "force_field_ref": {"type": "string"},
                    "box_ref": {"type": "string"},
                    "backend_profile_ref": {"type": "string"},
                    "trajectory_ref": {"type": "string"},
                    "structure": {"type": "string"},
                    "model": {"type": "string"},
                    "weight_ref": {"type": "string"},
                    "live_probe": {"type": "boolean"},
                    "preflight_arguments": {"type": "object"},
                    "execute": {"type": "boolean"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                },
                required=["task_id", "engine"],
            ),
            handler=chem_compute_project_prepare,
            output_schema=project_facade_output_schema(),
            annotations={
                "title": "Prepare a project task",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_project_structure_screen",
            description=(
                "Run the registered local ASE EMT candidate prescreen from a structure manifest "
                "with checked schema/hash/reference consistency (issuer authenticity is not "
                "verified), then return stable Top-K plus an in-memory VASP prepare "
                "preview. This operation never writes files, uploads inputs, submits jobs, "
                "materializes POTCAR, or establishes scientific qualification."
            ),
            input_schema=StructureScreeningRequest.model_json_schema(),
            handler=chem_compute_project_structure_screen,
            annotations={
                "title": "Screen structure candidates",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="chem_compute_project_status",
            description=(
                "Read one task's scheduler and engine progress through a compact project facade. "
                "By default this returns a read-only plan; explicit execution keeps the existing "
                "remote authorization and ownership checks. Running single VASP/Gaussian tasks "
                "also attempt a bounded provisional result read unless include_intermediate=false."
            ),
            input_schema=object_schema(
                {
                    "run_id": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "project_root": {"type": "string", "minLength": 1},
                    "task_id": {"type": "string", "minLength": 1},
                    "engine": {"type": "string", "minLength": 1},
                    "workdir": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "tpr_path": {"type": "string"},
                    "deffnm": {"type": "string"},
                    "job_name": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "include_scheduler": {"type": "boolean"},
                    "include_progress": {"type": "boolean"},
                    "include_intermediate": {"type": "boolean", "default": True},
                    "require_authenticated_source": {"type": "boolean"},
                    "manifest_path": {"type": "string"},
                    "execute": {"type": "boolean"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                },
                required=["task_id"],
            ),
            handler=chem_compute_project_status,
            output_schema=project_facade_output_schema(),
            annotations={
                "title": "Read project task status",
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_project_submit",
            description=(
                "Submit one project task through the engine-specific runner. The user supplies "
                "project/task/engine inputs; internal authorization and lifecycle fields are generated "
                "by the router, while remote submission remains explicitly opt-in."
            ),
            input_schema=object_schema(
                {
                    "run_id": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "project_root": {"type": "string", "minLength": 1},
                    "task_id": {"type": "string", "minLength": 1},
                    "engine": {"type": "string", "minLength": 1},
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "task_family": {"type": "string"},
                    "request_id": {"type": "string"},
                    "submission_locator": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "input_file": {"type": "string"},
                    "mpi_library": {"type": "string"},
                    "mpi_type": {"type": "string"},
                    "launcher": {"type": "string", "enum": ["srun", "mpirun"]},
                    "scheduler_dependency": {"type": "string"},
                    "authorized_nodes": {"type": "array", "items": {"type": "string"}},
                    "scientific_spec": {"type": "object"},
                    "tpr_path": {"type": "string"},
                    "deffnm": {"type": "string"},
                    "job_name": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "parameters": {"type": "object"},
                    "resources": {"type": "object"},
                    "submit_arguments": {"type": "object"},
                    "execute": {"type": "boolean"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                },
                required=["task_id", "engine"],
            ),
            handler=chem_compute_project_submit,
            output_schema=project_facade_output_schema(),
            annotations={
                "title": "Submit a project task",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_project_collect",
            description=(
                "Collect outputs for one project task through the engine-specific transfer boundary. "
                "By default this returns a dry-run preview; set execute=true to opt into "
                "project-scoped collection."
            ),
            input_schema={
                **object_schema(
                    {
                        "run_id": {"type": "string"},
                        "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                        "project_root": {"type": "string", "minLength": 1},
                        "task_id": {"type": "string", "minLength": 1},
                        "engine": {"type": "string", "minLength": 1},
                        "workdir": {"type": "string"},
                        "remote_workdir": {"type": "string"},
                        "tpr_path": {"type": "string"},
                        "deffnm": {"type": "string"},
                        "job_name": {"type": "string"},
                        "module": {"type": "string"},
                        "executable": {"type": "string"},
                        "local_dir": {"type": "string"},
                        "backend": {"type": "string"},
                        "target": {"type": "string"},
                        "artifact_names": {"type": "array", "items": {"type": "string"}},
                        "project_lease_path": {"type": "string"},
                        "lease_id": {"type": "string"},
                        "manifest_path": {"type": "string"},
                        "logical_task_id": {"type": "string"},
                        "parameters": {"type": "object"},
                        "resources": {"type": "object"},
                        "collect_arguments": {"type": "object"},
                        "require_authenticated_source": {"type": "boolean"},
                        "collector": {"type": "string", "enum": ["vasp_submission"]},
                        "submission_output": native_output_schema,
                        "source_attestation": project_source_attestation_schema,
                        "dry_run": {"type": "boolean"},
                        "execute": {"type": "boolean"},
                        "execution_mode": {
                            "type": "string",
                            "enum": [item.value for item in ExecutionMode],
                            "default": ExecutionMode.ASSIST.value,
                        },
                    },
                    required=["task_id"],
                ),
                "$defs": {**native_output_definitions, **project_source_attestation_definitions},
            },
            handler=chem_compute_project_collect,
            output_schema=project_facade_output_schema(),
            annotations={
                "title": "Collect project task outputs",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_project_analyze",
            description=(
                "Run one bounded MD energy/MSD/RDF analysis with cluster GROMACS, parse a Gaussian "
                "log, or inspect collected VASP outputs/DOS from the project/cluster, then return "
                "non-promoting observations plus scientific warnings."
            ),
            input_schema=object_schema(
                {
                    "run_id": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "project_root": {"type": "string", "minLength": 1},
                    "task_id": {"type": "string", "minLength": 1},
                    "engine": {"type": "string", "enum": ["md", "gaussian", "vasp"]},
                    "workdir": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "tpr_path": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "runtime_prefix": {"type": "string", "minLength": 1},
                    "analysis_kind": {
                        "type": "string",
                        "enum": ["energy", "msd", "rdf", "log", "output", "convergence", "dos"],
                    },
                    **GromacsRdfParameters.model_json_schema()["properties"],
                    **GromacsMsdParameters.model_json_schema()["properties"],
                    "dos_projection": {"type": "string", "enum": ["total", "spd", "element_spd"]},
                    "dos_elements": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
                    "analysis_source_path": {"type": "string"},
                    "analysis_output_name": {"type": "string"},
                    "analysis_selection": {"type": "string"},
                    "analysis_index_path": {"type": "string"},
                    "log_path": {"type": "string"},
                    "gaussian_log_name": {"type": "string"},
                    "vasp_output_dir": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "task_family": {"type": "string"},
                    "parser": {"type": "string"},
                    "local_dir": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "resources": {"type": "object"},
                    "analyze_arguments": {"type": "object"},
                    "authorization_ticket_path": {"type": "string"},
                    "require_authenticated_source": {"type": "boolean"},
                    "execute": {"type": "boolean"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                },
                required=["task_id"],
            ),
            handler=chem_compute_project_analyze,
            output_schema=project_facade_output_schema(),
            annotations={
                "title": "Analyze a project computation result",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_real_run_plan",
            description=(
                "Plan mode-appropriate Chem Compute MCP steps for a real run "
                "without executing side effects or promoting scientific success."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "task_family": {"type": "string"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                    },
                },
                required=["engine"],
            ),
            handler=chem_compute_real_run_plan,
        ),
        ToolSpec(
            name="chem_compute_real_run_preflight",
            description=(
                "Plan or delegate submit-readiness checks for a VASP or Gaussian real run "
                "through existing MCP tools without approving final inputs."
            ),
            input_schema=passthrough_object_schema(
                {
                    "engine": {"type": "string"},
                    "workdir": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "task_family": {"type": "string"},
                    "target": {"type": "string"},
                    "backend": {"type": "string"},
                    "target_arguments": {"type": "object"},
                    "preflight_arguments": {"type": "object"},
                    "execute": {"type": "boolean"},
                },
                required=["engine"],
            ),
            handler=chem_compute_real_run_preflight,
        ),
        ToolSpec(
            name="chem_compute_real_run_submit",
            description=(
                "Plan or delegate authorized VASP/Gaussian submission through existing MCP "
                "submit tools while preserving authorization and non-promotion boundaries."
            ),
            input_schema=passthrough_object_schema(
                {
                    "engine": {"type": "string"},
                    "request_id": {"type": "string"},
                    "submission_locator": {"type": "string"},
                    "submission_ref": {
                        "type": "object",
                        "properties": {
                            "ref_id": {"type": "string"},
                            "ref_type": {"type": "string"},
                        },
                        "required": ["ref_id", "ref_type"],
                        "additionalProperties": False,
                    },
                    "workdir": {"type": "string"},
                    "task_family": {"type": "string"},
                    "target": {"type": "string"},
                    "backend": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_root": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "target_arguments": {"type": "object"},
                    "submit_arguments": {"type": "object"},
                    "execute": {"type": "boolean"},
                },
                required=["engine"],
            ),
            handler=chem_compute_real_run_submit,
        ),
        ToolSpec(
            name="chem_compute_real_run_status",
            description=(
                "Read scheduler and engine progress for a VASP or Gaussian run through existing "
                "MCP tools without treating scheduler completion as scientific success."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "queue_workdir_prefix": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "workdirs": {"type": "array", "items": {"type": "string"}},
                    "include_scheduler": {"type": "boolean"},
                    "include_progress": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_root": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "execute": {"type": "boolean"},
                    "scheduler_arguments": {"type": "object"},
                    "progress_arguments": {"type": "object"},
                    "snapshot_arguments": {"type": "object"},
                },
                required=["engine"],
            ),
            handler=chem_compute_real_run_status,
        ),
        ToolSpec(
            name="chem_compute_real_run_preview",
            description=(
                "Plan or execute a bounded read-only remote file preview through existing MCP "
                "tail/log tools without promoting preview text to evidence."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "target": {"type": "string"},
                    "backend": {"type": "string"},
                    "path": {"type": "string"},
                    "log_path": {"type": "string"},
                    "lines": {"type": "integer", "minimum": 1, "maximum": 5000},
                    "execute": {"type": "boolean"},
                },
                required=["engine"],
            ),
            handler=chem_compute_real_run_preview,
        ),
        ToolSpec(
            name="chem_compute_real_run_collect",
            description=(
                "By default, return a dry-run preview for VASP or Gaussian artifact collection. "
                "Set execute=true to opt into authorized transfer; an explicit dry_run=true "
                "always remains a preview and skips authorization and transfer. "
                "Choose collector=canonical_local with canonical_input to verify and import "
                "local source bytes for four-engine parsing, without remote transfer or "
                "authenticating the original source issuer. Choose collector=vasp_submission "
                "with submission_output for original signed service/native collection and "
                "bounded byte reads; remote identity comes from original history. Set "
                "require_authenticated_source=true to fail closed unless the signed source "
                "path is selected. A generic source_attestation is accepted only as a "
                "strict envelope; collection remains blocked until a trusted verifier is configured."
            ),
            input_schema={
                **object_schema(
                    {
                        "engine": {"type": "string"},
                        "collector": {
                            "type": "string",
                            "enum": ["canonical_local", "vasp_submission"],
                        },
                        "canonical_input": canonical_parser_schema(),
                        "submission_output": native_output_schema,
                        "source_attestation": source_attestation_schema,
                        "target": {"type": "string"},
                        "backend": {"type": "string"},
                        "remote_workdir": {"type": "string"},
                        "local_dir": {"type": "string"},
                        "artifact_names": {"type": "array", "items": {"type": "string"}},
                        "dry_run": {"type": "boolean"},
                        "authorization_ticket": {"type": "string"},
                        "authorization_ticket_path": {"type": "string"},
                        "execute": {"type": "boolean"},
                        "require_authenticated_source": {"type": "boolean"},
                    },
                    required=["engine"],
                ),
                "$defs": {**native_output_definitions, **source_attestation_definitions},
                "allOf": [
                    {
                        "if": {
                            "properties": {"collector": {"const": "canonical_local"}},
                            "required": ["collector"],
                        },
                        "then": {"required": ["canonical_input"]},
                        "else": {
                            "if": {
                                "properties": {"collector": {"const": "vasp_submission"}},
                                "required": ["collector"],
                            },
                            "then": {
                                "required": ["submission_output"],
                                "properties": {"engine": {"const": "vasp"}},
                            },
                            "else": {"required": ["remote_workdir", "local_dir"]},
                        },
                    }
                ],
            },
            handler=chem_compute_real_run_collect,
            annotations={
                "title": "Collect real-run artifacts",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_real_run_parse",
            description=(
                "Parse outputs with existing parser tools or explicitly select canonical "
                "four-engine engineering parsing with verified local source receipts. "
                "Select parser=vasp_submission with submission_output for actual directory "
                "parsing of pinned original service outputs; select remote bytes (default) or "
                "four pinned completed local materializations. Both preview by default and "
                "require explicit execute=true and bounded byte budgets. Local source recovery "
                "uses read-only history/files without transport or current write-ticket issuance; "
                "parsing uses a private temporary external snapshot."
            ),
            input_schema={
                **object_schema(
                    {
                        "engine": {"type": "string"},
                        "parser": {"type": "string"},
                        "canonical_input": canonical_parser_schema(),
                        "submission_output": native_output_schema,
                        "path": {"type": "string"},
                        "log_text": {"type": "string"},
                        "max_bytes": {"type": "integer"},
                        "execute": {"type": "boolean"},
                        "dry_run": {"type": "boolean"},
                    },
                    required=["engine"],
                ),
                "$defs": native_output_definitions,
                "allOf": [
                    {
                        "if": {
                            "properties": {"parser": {"const": "vasp_submission"}},
                            "required": ["parser"],
                        },
                        "then": {
                            "required": ["submission_output"],
                            "properties": {
                                "engine": {"const": "vasp"},
                                "submission_output": {
                                    "properties": {"operation": {"const": "parse"}},
                                    "required": ["operation"],
                                },
                            },
                        },
                    }
                ],
            },
            handler=chem_compute_real_run_parse,
        ),
        ToolSpec(
            name="chem_compute_real_run_qualify",
            description=(
                "Assess results through existing gates or canonical four-engine engineering "
                "assessment bound to the persisted parser receipt; claims remain prohibited."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "parser": {"type": "string"},
                    "canonical_input": canonical_parser_schema(),
                    "task_family": {"type": "string"},
                    "workdir": {"type": "string"},
                    "gate_tool": {"type": "string"},
                    "gate_arguments": {"type": "object"},
                    "execute": {"type": "boolean"},
                },
                required=["engine"],
            ),
            handler=chem_compute_real_run_qualify,
        ),
        ToolSpec(
            name="chem_compute_real_run_record",
            description=(
                "Plan or append a real-run execution record through the authorization MCP "
                "without promoting the record to scientific evidence."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "ticket_path": {"type": "string"},
                    "run_id": {"type": "string"},
                    "command": {"type": "string"},
                    "status": {"type": "string"},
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
                    "execute": {"type": "boolean"},
                },
                required=["engine"],
            ),
            handler=chem_compute_real_run_record,
        ),
        ToolSpec(
            name="chem_compute_real_run_cancel",
            description=(
                "Plan or delegate an authorization-gated real-run cancellation through existing "
                "remote MCP tools without bypassing scheduler authorization."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "task_id": {"type": "string"},
                    "project_root": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "target": {"type": "string"},
                    "scheduler": {"type": "string"},
                    "job_id": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "execute": {"type": "boolean"},
                },
                required=["engine"],
            ),
            handler=chem_compute_real_run_cancel,
        ),
        ToolSpec(
            name="chem_compute_campaign_validate_ledger",
            description="Validate an engine-neutral campaign task ledger and classify ready/blocked tasks.",
            input_schema=object_schema({"ledger": {"type": "object"}}, required=["ledger"]),
            handler=chem_compute_campaign_validate_ledger,
        ),
        ToolSpec(
            name="chem_compute_campaign_evaluate_resource_policy",
            description="Evaluate generic node/resource policy constraints against normalized node and job snapshots.",
            input_schema=object_schema(
                {
                    "nodes": {"type": "array", "items": {"type": "object"}},
                    "active_jobs": {"type": "array", "items": {"type": "object"}},
                    "policy": {"type": "object"},
                },
                required=["nodes", "policy"],
            ),
            handler=chem_compute_campaign_evaluate_resource_policy,
        ),
        ToolSpec(
            name="chem_compute_campaign_idempotency_check",
            description="Check whether a campaign task already has an active equivalent job before submit/rehome.",
            input_schema=object_schema(
                {
                    "task": {"type": "object"},
                    "active_jobs": {"type": "array", "items": {"type": "object"}},
                    "ledger_tasks": {"type": "array", "items": {"type": "object"}},
                },
                required=["task"],
            ),
            handler=chem_compute_campaign_idempotency_check,
        ),
        ToolSpec(
            name="chem_compute_campaign_discover_artifacts",
            description="Discover common local campaign artifacts from a task workdir with confidence labels.",
            input_schema=object_schema(
                {"workdir": {"type": "string"}, "engine": {"type": "string"}},
                required=["workdir"],
            ),
            handler=chem_compute_campaign_discover_artifacts,
        ),
        ToolSpec(
            name="chem_compute_campaign_plan_followups",
            description="Normalize gate status and produce task-family-aware required follow-up actions.",
            input_schema=object_schema({"task": {"type": "object"}}, required=["task"]),
            handler=chem_compute_campaign_plan_followups,
        ),
        ToolSpec(
            name="chem_compute_campaign_record_recovery_lineage",
            description="Record a generic recovery lineage entry and whether the scientific system changed.",
            input_schema=object_schema(
                {
                    "parent_task": {"type": "object"},
                    "recovery_task": {"type": "object"},
                    "failure_class": {"type": "string"},
                    "changed_parameters": {"type": "object"},
                },
                required=["parent_task", "recovery_task"],
            ),
            handler=chem_compute_campaign_record_recovery_lineage,
        ),
        ToolSpec(
            name="chem_compute_campaign_plan_dag",
            description="Classify ready, blocked, active, and closed tasks from an engine-neutral DAG.",
            input_schema=object_schema({"tasks": {"type": "array", "items": {"type": "object"}}}),
            handler=chem_compute_campaign_plan_dag,
        ),
        ToolSpec(
            name="chem_compute_campaign_evaluate_triggers",
            description="Evaluate generic metric triggers for conditional campaign expansion or closure.",
            input_schema=object_schema(
                {
                    "metrics": {"type": "object"},
                    "triggers": {"type": "array", "items": {"type": "object"}},
                }
            ),
            handler=chem_compute_campaign_evaluate_triggers,
        ),
        ToolSpec(
            name="chem_compute_campaign_evidence_matrix",
            description="Build a conclusion/evidence matrix from task gates and evidence records.",
            input_schema=object_schema({"tasks": {"type": "array", "items": {"type": "object"}}}),
            handler=chem_compute_campaign_evidence_matrix,
        ),
        ToolSpec(
            name="chem_compute_campaign_hash_manifest",
            description="Write-free SHA-256 transfer/hash manifest for local campaign artifact paths.",
            input_schema=object_schema(
                {
                    "paths": {"type": "array", "items": {"type": "string"}},
                    "source_root": {"type": "string"},
                },
                required=["paths"],
            ),
            handler=chem_compute_campaign_hash_manifest,
        ),
        ToolSpec(
            name="chem_compute_campaign_plan_candidate_structures",
            description=(
                "Build an engine-neutral candidate-structure manifest from slab/site, "
                "adsorption, fragment, or scan seeds without writing files or running compute."
            ),
            input_schema=object_schema(
                {
                    "campaign_id": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "seeds": {"type": "array", "items": {"type": "object"}},
                },
                required=["seeds"],
            ),
            handler=chem_compute_campaign_plan_candidate_structures,
        ),
        ToolSpec(
            name="chem_compute_research_list_plans",
            description=(
                "Read-only discovery of project-local research plans. Returns safe plan summaries, "
                "the existing resume token only for waiting plans, and fixed skip diagnostics for "
                "corrupt records; never executes, resumes, polls, or changes a plan."
            ),
            input_schema=object_schema(
                {
                    "project_root": {"type": "string", "minLength": 1},
                    "status": {
                        "type": "string",
                        "enum": [
                            "blocked",
                            "cancelled",
                            "completed",
                            "executing",
                            "failed",
                            "needs_information",
                            "partial_failed",
                            "planned",
                            "review",
                            "waiting",
                            "unknown",
                        ],
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                }
            ),
            handler=chem_compute_research_list_plans,
            annotations={
                "title": "Discover saved research plans",
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="chem_compute_research_orchestrate",
            description=(
                "Single internal orchestration entry for Codex: turn the user's research question, "
                "characterization, materials, and allowed resources into an inspectable plan, then "
                "optionally run prepare/submit/monitor/collect/analyze through existing project tools. "
                "The registered vasp.collect-analyze.v1 recipe collects explicitly named existing "
                "VASP outputs and analyzes the verified local copy; it does not submit a calculation. "
                "It requires task_id, workdir, target, remote_workdir, artifact_names, local_dir, and "
                "analysis_kind in recipe_inputs; analysis_kind is output or convergence. Values "
                "bind through declarations and validated "
                "predecessor receipts. "
                "Users do not prepare task graphs or tool calls. Preview is the default; execute=true "
                "may submit within existing project authorization, never invents scientific parameters, "
                "and requires durable plan/receipt saves. Unsupported routes remain previews."
            ),
            input_schema=object_schema(
                {
                    "research_question": {"type": "string", "minLength": 1},
                    "characterization": {
                        "oneOf": [
                            {"type": "string"},
                            {"type": "array", "items": {"type": "string"}},
                            {"type": "object"},
                        ]
                    },
                    "materials": {"type": "array", "items": {"type": "string"}},
                    "available_resources": {"type": "object"},
                    "project_root": {"type": "string", "minLength": 1},
                    "recipe_id": {"type": "string", "minLength": 1},
                    "recipe_inputs": {"type": "object"},
                    "steps": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "step_id": {"type": "string", "minLength": 1},
                                "tool_name": {"type": "string", "minLength": 1},
                                "arguments": {"type": "object"},
                                "depends_on": {"type": "array", "items": {"type": "string"}},
                                "after_terminal": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "Wait for a submit-parent monitor's confirmed terminal job identity; no successful-data dependency.",
                                },
                                "stage_kind": {"type": "string"},
                                "resume_policy": {"type": "string"},
                                "terminal_statuses": {"type": "array", "items": {"type": "string"}},
                                "poll_after_seconds": {"type": ["integer", "null"], "minimum": 0},
                                "result_requirements": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                            },
                            "required": ["step_id", "tool_name"],
                            "additionalProperties": False,
                        },
                    },
                    "execute": {"type": "boolean"},
                },
                required=["research_question", "available_resources"],
            ),
            handler=chem_compute_research_orchestrate,
            annotations={
                "title": "Coordinate a research calculation",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_research_continue",
            description=(
                "Continue a previously waiting research plan from its project-local plan record. "
                "The current monitor stage is invoked again; completed prerequisite stages are not "
                "repeated, and collection/analysis remain blocked until a terminal observation exists."
            ),
            input_schema=object_schema(
                {
                    "project_root": {"type": "string", "minLength": 1},
                    "plan_id": {"type": "string", "minLength": 1},
                    "resume_token": {"type": "string", "minLength": 1},
                    "execute": {"type": "boolean"},
                },
                required=["project_root", "plan_id", "resume_token"],
            ),
            handler=chem_compute_research_continue,
            annotations={
                "title": "Continue a research calculation",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_research_replan",
            description=(
                "Validate answers to a saved clarification plan and persist a new read-only "
                "plan with parent lineage. Answers are bound to request_id and answer_type; "
                "the parent is never overwritten, project tools are never called, and execute "
                "is not supported by this entry. Scientific decisions, authorization and "
                "dispatch remain separate gates."
            ),
            input_schema=object_schema(
                {
                    "project_root": {"type": "string", "minLength": 1},
                    "parent_plan_id": {"type": "string", "minLength": 1},
                    "answers": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "request_id": {"type": "string", "minLength": 1},
                                "value": {},
                            },
                            "required": ["request_id", "value"],
                            "additionalProperties": False,
                        },
                    },
                    "execute": {"type": "boolean"},
                },
                required=["project_root", "parent_plan_id", "answers"],
            ),
            handler=chem_compute_research_replan,
            annotations={
                "title": "Replan from clarification answers",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="chem_compute_text_input_hygiene",
            description=(
                "Scan or normalize current-workdir computational text inputs for LF, UTF-8 BOM, "
                "and binary-safe role handling across schedulers, VASP, Gaussian, ORCA, CP2K, "
                "QE, LAMMPS, GROMACS, xTB/CREST, and manifests."
            ),
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "mode": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "preflight_issue_status": {"type": "string"},
                    "treat_potcar_as_text_input": {"type": "boolean"},
                    "max_file_bytes": {"type": "integer"},
                    "timeout_seconds": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=chem_compute_text_input_hygiene,
        ),
        ToolSpec(
            name="chem_compute_recommend_engine_settings",
            description=(
                "Build a read-only, research-backed engine settings recommendation package. "
                "The router emits a Codex/web/literature evidence search plan, gates caller-supplied "
                "external evidence, and delegates implemented engine recommendations such as VASP."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "task_family": {"type": "string"},
                    "system_type": {"type": "string"},
                    "structure_path": {"type": "string"},
                    "method_profile": {"type": "string"},
                    "surface_axis": {"type": "string"},
                    "adsorbate_indices": {"type": "array", "items": {"type": "integer"}},
                    "slab_indices": {"type": "array", "items": {"type": "integer"}},
                    "fixed_layer_count": {"type": "integer", "minimum": 1},
                    "evidence_mode": {"type": "string"},
                    "external_evidence_results": {"type": "array", "items": {"type": "object"}},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                },
                required=["engine", "workdir"],
            ),
            handler=chem_compute_recommend_engine_settings,
        ),
        ToolSpec(
            name="chem_compute_side_effect_policy",
            description="Return the shared side-effect level contract used by Chem Compute MCP tools.",
            input_schema=object_schema({}),
            handler=chem_compute_side_effect_policy,
        ),
    ]


def compute_domain_servers() -> list[str]:
    return [server for server in SERVER_CHOICES if server != "compute"]


def normalize_compute_server_name(value: Any) -> str:
    text = str(value or "").strip()
    if text.startswith("chem-"):
        text = text[len("chem-") :]
    if text.endswith("-mcp"):
        text = text[: -len("-mcp")]
    text = text.replace("_", "-")
    aliases = {
        "remote": "remote-cluster",
        "remote-cluster": "remote-cluster",
        "cluster": "remote-cluster",
        "slurm": "remote-cluster",
        "transfer": "remote-transfer",
        "remote-transfer": "remote-transfer",
        "compute": "compute",
    }
    return aliases.get(text, text)


def raw_compute_server_name(value: Any) -> str:
    text = str(value or "").strip()
    if text.startswith("chem-"):
        text = text[len("chem-") :]
    if text.endswith("-mcp"):
        text = text[: -len("-mcp")]
    return text.replace("_", "-")


def suggest_compute_server(server: str) -> str | None:
    if server in {"remote", "cluster", "slurm"}:
        return "remote-cluster"
    if server in {"gauss", "g16"}:
        return "gaussian"
    if server in {"xfer", "transfer"}:
        return "remote-transfer"
    for available in compute_domain_servers():
        if server and (server in available or available in server):
            return available
    return None


def chem_compute_list_servers(arguments: JsonDict) -> JsonDict:
    _ = arguments
    servers = compute_domain_servers()
    server_metadata = {
        server: {
            "access": "diagnostic_direct_server",
            "recommended_entrypoint": "chem-compute",
            "production_registration": False,
        }
        for server in servers
    }
    return {
        "contract_version": "chem.mcp.router.v1",
        "server_version": runtime_server_version(),
        "status": "ok",
        "servers": servers,
        "server_count": len(servers),
        "router_server": "chem-compute",
        "router_only": True,
        "server_metadata": server_metadata,
        "boundary": (
            "router is the normal entrypoint; direct domain servers are diagnostic-only "
            "and retain their original side-effect, authorization, and scientific-evidence boundaries"
        ),
        "can_promote_to_success": False,
    }


def chem_compute_authority_status(arguments: JsonDict) -> JsonDict:
    _ = arguments
    return {
        "contract_version": "chem.mcp.authority-status.v1",
        **authority_configuration_status(),
        "can_promote_to_success": False,
    }


def chem_compute_list_tools(arguments: JsonDict) -> JsonDict:
    raw_server = raw_compute_server_name(arguments.get("server"))
    server = normalize_compute_server_name(arguments.get("server"))
    try:
        execution_mode = normalize_execution_mode(
            arguments.get("execution_mode"), default=configured_execution_mode()
        )
    except ValueError as exc:
        return {
            "contract_version": "chem.mcp.discovery.v1",
            "status": "error",
            "requested_server": raw_server,
            "server": server,
            "server_alias_used": raw_server if raw_server and raw_server != server else None,
            "tool_count": 0,
            "tools": [],
            "execution_mode": None,
            "error": canonical_mcp_error(
                code="invalid_execution_mode",
                message=str(exc),
                details={"allowed_modes": [item.value for item in ExecutionMode]},
            ),
            "can_promote_to_success": False,
        }
    if server not in compute_domain_servers():
        return {
            "contract_version": "chem.mcp.discovery.v1",
            "status": "error",
            "requested_server": raw_server,
            "server": server,
            "server_alias_used": raw_server if raw_server and raw_server != server else None,
            "tool_count": 0,
            "tools": [],
            "execution_mode": execution_mode.value,
            "error": canonical_mcp_error(
                code="unknown_server",
                message="The requested Chem Compute MCP server is not available.",
                details={
                    "suggested_server": suggest_compute_server(raw_server),
                    "available_servers": compute_domain_servers(),
                },
            ),
            "can_promote_to_success": False,
        }
    tools = [
        mcp_tool_discovery_row(server, tool, mode=execution_mode)
        for tool in build_tools(server).values()
    ]
    return {
        "contract_version": "chem.mcp.discovery.v1",
        "status": "ok",
        "requested_server": raw_server,
        "server": server,
        "server_alias_used": raw_server if raw_server and raw_server != server else None,
        "tool_count": len(tools),
        "tools": tools,
        "execution_mode": execution_mode.value,
        "error": None,
        "can_promote_to_success": False,
    }


def chem_compute_call_tool(arguments: JsonDict) -> JsonDict:
    raw_server = raw_compute_server_name(arguments.get("server"))
    server = normalize_compute_server_name(arguments.get("server"))
    raw_tool = str(arguments.get("tool") or "").strip()
    try:
        execution_mode = normalize_execution_mode(
            arguments.get("execution_mode"), default=configured_execution_mode()
        )
    except ValueError as exc:
        outcome = {
            "requested_tool": raw_tool,
            "canonical_tool": None,
            "compatibility_alias_used": False,
            "handler_executed": False,
            "call_status": "error",
            "result_status": "failed",
            "payload": None,
            "error": canonical_mcp_error(
                code="invalid_execution_mode",
                message=str(exc),
                details={"allowed_modes": [item.value for item in ExecutionMode]},
            ),
        }
        return mcp_invocation_envelope(
            outcome,
            server=server,
            requested_server=raw_server,
            server_alias_used=None,
            execution_mode=execution_mode.value if "execution_mode" in locals() else None,
        )
    if server not in compute_domain_servers():
        outcome: JsonDict = {
            "requested_tool": raw_tool,
            "canonical_tool": None,
            "compatibility_alias_used": False,
            "handler_executed": False,
            "call_status": "error",
            "result_status": "failed",
            "payload": None,
            "error": canonical_mcp_error(
                code="unknown_server",
                message="The requested Chem Compute MCP server is not available.",
                details={
                    "suggested_server": suggest_compute_server(raw_server),
                    "available_servers": compute_domain_servers(),
                },
            ),
        }
        return mcp_invocation_envelope(
            outcome,
            server=server,
            requested_server=raw_server,
            server_alias_used=raw_server if raw_server and raw_server != server else None,
            execution_mode=execution_mode.value,
        )
    tools = build_tools(server)
    effective_decision_context = arguments.get("decision_context")
    if effective_decision_context is None:
        effective_decision_context = active_decision_context()
    canonical_target_tool = normalize_tool_call_name(server, raw_tool, tools)
    # Internal delegation is carried by the process-local contextvar.  A
    # caller-supplied argument must never be able to forge this trust boundary.
    internal_scope = internal_execution_scope_active()
    authority_receipt = active_decision_authority_receipt()
    if (
        canonical_target_tool in tools
        and not internal_scope
        and execution_authority_required(
            server=server,
            tool=canonical_target_tool,
            arguments={
                **dict(arguments.get("arguments") or {}),
                "execution_mode": execution_mode.value,
            },
            mode=execution_mode,
        )
    ):
        _ensure_controlled_authority(execution_mode, effective_decision_context)
        if active_decision_context() != effective_decision_context or authority_receipt is None:
            authority_receipt = readback_decision_authority(effective_decision_context)
        error = _authority_error_with_diagnostics(
            authority_error(
                effective_decision_context,
                require_readback=True,
                readback=authority_receipt,
            )
        )
        if error is not None:
            outcome = {
                "requested_tool": raw_tool,
                "canonical_tool": canonical_target_tool,
                "compatibility_alias_used": raw_tool != canonical_target_tool,
                "handler_executed": False,
                "call_status": "error",
                "result_status": "failed",
                "payload": None,
                "error": error,
            }
            return mcp_invocation_envelope(
                outcome,
                server=server,
                requested_server=raw_server,
                server_alias_used=raw_server if raw_server and raw_server != server else None,
                execution_mode=execution_mode.value,
            )
    target_arguments = dict(arguments.get("arguments") or {})
    target_arguments.pop("decision_context", None)
    target_arguments.pop("execution_mode", None)
    execution_binding = arguments.get("execution_binding")
    scope = (
        internal_execution_scope()
        if internal_scope
        else decision_authority_scope(effective_decision_context, authority_receipt)
    )
    with scope:
        outcome = invoke_mcp_tool(
            server=server,
            requested_tool=raw_tool,
            tools=tools,
            arguments=target_arguments,
            execution_mode=execution_mode,
            execution_binding=execution_binding if isinstance(execution_binding, dict) else None,
        )
    return mcp_invocation_envelope(
        outcome,
        server=server,
        requested_server=raw_server,
        server_alias_used=raw_server if raw_server and raw_server != server else None,
        execution_mode=execution_mode.value,
    )


def chem_compute_real_run_plan(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    task_family = optional_string(arguments.get("task_family")) or "default"
    mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    if mode is not ExecutionMode.CONTROLLED:
        if engine not in {"vasp", "gaussian", "md", "ml", "structure"}:
            return {
                "status": "BLOCK",
                "blockers": ["unsupported_engine"],
                "engine": engine,
                "side_effects_executed": False,
            }
        return {
            "status": "ok",
            "schema_version": "chem_compute_real_run_plan.v1",
            "execution_mode": mode.value,
            "engine": engine,
            "task_family": task_family,
            "steps": [
                {"step": action, "server": "compute", "tool": f"chem_compute_project_{action}"}
                for action in ("prepare", "submit", "status", "collect", "analyze")
            ],
            "authorization": "Reuse the project lease for remote writes; internal tickets and records are automatic.",
            **(
                {
                    "daily_project_tools": {
                        "route": "chem_compute_project_route",
                        "existing_job": "chem_compute_project_adopt",
                        "independent_tasks": "chem_compute_project_batch",
                        "scientific_check": "chem_compute_project_vasp_assess",
                        "next_stage": "chem_compute_project_advance",
                        "free_energy_ev": "chem_compute_project_free_energy",
                    }
                }
                if engine == "vasp"
                else {}
            ),
            "warnings": [
                "Plan describes available project entrypoints; backend and task-family checks still determine which operations are implemented."
            ],
            "side_effects_executed": False,
            "scheduler_completed_is_scientific_success": False,
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    if engine == "vasp":
        steps = [
            {
                "step": "decision_source",
                "server": "campaign_or_method_advisor",
                "purpose": "confirm research decision refs or manual reproduction source",
                "side_effect": "none",
            },
            {
                "step": "structure_package",
                "server": "structure",
                "tool": "structure_prepare_canonical_package",
                "purpose": "check source, canonical structure, conversion receipt, and structure gate",
                "side_effect": "none",
            },
            {
                "step": "input_bundle",
                "server": "vasp",
                "tool": "vasp_input_bundle_compile",
                "purpose": "compile or verify INCAR, KPOINTS, POSCAR, and POTCAR safe summary",
                "side_effect": "local_write_only_when_explicitly_authorized",
            },
            {
                "step": "parameter_reasons",
                "server": "vasp",
                "tool": "vasp_parameter_reason_coverage",
                "purpose": "make critical INCAR choices explainable before submit",
                "side_effect": "none",
            },
            {
                "step": "authorization",
                "server": "authorization",
                "tool": "authorization_create_ticket",
                "purpose": "authorize allowed commands, resources, target, and stop conditions",
                "side_effect": "authorization_record_only",
            },
            {
                "step": "submit",
                "server": "vasp",
                "tool": "submit_canonical_vasp_task",
                "requires_ticket": True,
                "purpose": "submit only after preflight and authorization gates pass",
                "side_effect": "remote_scheduler_write",
            },
            {
                "step": "status",
                "server": "remote-cluster",
                "tool": "remote_job_detail",
                "purpose": "read scheduler state without treating it as scientific success",
                "side_effect": "read_only",
            },
            {
                "step": "progress",
                "server": "remote-cluster",
                "tool": "remote_vasp_progress",
                "purpose": "read OUTCAR/OSZICAR progress separately from scheduler state",
                "side_effect": "read_only",
            },
            {
                "step": "collect",
                "server": "remote-transfer",
                "tool": "remote_collect_vasp_artifacts",
                "purpose": "collect bounded artifacts with checksums",
                "side_effect": "authorized_transfer",
            },
            {
                "step": "parse",
                "server": "vasp",
                "tool": "vasp_parse_vasprun",
                "purpose": "parse outputs without claiming scientific success",
                "side_effect": "none",
            },
            {
                "step": "result_qualification",
                "server": "vasp",
                "tool": "vasp_acceptance_check",
                "purpose": "separate parser success from result qualification",
                "side_effect": "none",
            },
            {
                "step": "execution_record",
                "server": "authorization",
                "tool": "authorization_record_execution",
                "purpose": "record command/job/artifact outcome after execution",
                "side_effect": "record_only",
            },
            {
                "step": "cancel_if_needed",
                "server": "chem-compute",
                "tool": "chem_compute_real_run_cancel",
                "requires_ticket": True,
                "purpose": "stop an authorized job only when operator requests cancellation",
                "side_effect": "remote_scheduler_write_when_authorized",
            },
        ]
    elif engine == "gaussian":
        steps = [
            {
                "step": "molecule_readiness",
                "server": "gaussian",
                "tool": "gaussian_submit_ready_task",
                "purpose": "confirm molecule source plus charge and spin readiness",
                "side_effect": "none",
            },
            {
                "step": "route_and_parameter_reasons",
                "server": "gaussian",
                "tool": "gaussian_parameter_reason_coverage",
                "purpose": "make method, basis, route, charge, spin, and resources explainable",
                "side_effect": "none",
            },
            {
                "step": "authorization",
                "server": "authorization",
                "tool": "authorization_create_ticket",
                "purpose": "authorize allowed commands, resources, target, and stop conditions",
                "side_effect": "authorization_record_only",
            },
            {
                "step": "remote_environment",
                "server": "remote-cluster",
                "tool": "remote_gaussian_module_probe",
                "purpose": "check module and scratch readiness before submit",
                "side_effect": "read_only",
            },
            {
                "step": "submit",
                "server": "remote-cluster",
                "tool": "remote_submit_canonical_gaussian_task",
                "requires_ticket": True,
                "purpose": "submit only after readiness and authorization gates pass",
                "side_effect": "remote_scheduler_write",
            },
            {
                "step": "status",
                "server": "remote-cluster",
                "tool": "remote_gaussian_status",
                "purpose": "read scheduler state without treating it as scientific success",
                "side_effect": "read_only",
            },
            {
                "step": "progress",
                "server": "remote-cluster",
                "tool": "remote_gaussian_progress",
                "purpose": "read log progress separately from scheduler state",
                "side_effect": "read_only",
            },
            {
                "step": "collect",
                "server": "remote-transfer",
                "tool": "remote_collect_gaussian_outputs",
                "purpose": "collect bounded Gaussian outputs with hashes",
                "side_effect": "authorized_transfer",
            },
            {
                "step": "parse",
                "server": "gaussian",
                "tool": "gaussian_parse_log_summary",
                "purpose": "parse logs without treating normal termination as final science",
                "side_effect": "none",
            },
            {
                "step": "result_qualification",
                "server": "gaussian",
                "tool": "gaussian_gate_minimum",
                "purpose": "separate normal termination and parser success from scientific gate status",
                "side_effect": "none",
            },
            {
                "step": "execution_record",
                "server": "authorization",
                "tool": "authorization_record_execution",
                "purpose": "record command/job/artifact outcome after execution",
                "side_effect": "record_only",
            },
            {
                "step": "cancel_if_needed",
                "server": "remote-cluster",
                "tool": "remote_cancel_own_gaussian_job",
                "requires_ticket": True,
                "purpose": "stop an authorized job only when operator requests cancellation",
                "side_effect": "remote_scheduler_write_when_authorized",
            },
        ]
    else:
        return {
            "status": "BLOCK",
            "engine": engine,
            "task_family": task_family,
            "blockers": ["unsupported_engine"],
            "supported_engines": ["vasp", "gaussian"],
            "side_effects_executed": False,
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    return {
        "status": "ok",
        "schema_version": "chem_compute_real_run_plan.v1",
        "engine": engine,
        "task_family": task_family,
        "steps": steps,
        "side_effects_executed": False,
        "scheduler_completed_is_scientific_success": False,
        "parser_success_is_scientific_success": False,
        "publication_ready": False,
        "can_promote_to_success": False,
        "qualification_boundary": (
            "This is an operator plan only. It does not submit jobs, approve final inputs, "
            "collect evidence packets, or release scientific claims."
        ),
    }


def lifecycle_target_tool(server: str, tool: str, arguments: JsonDict) -> JsonDict:
    return {
        "server": server,
        "tool": tool,
        "arguments": arguments,
    }


def lifecycle_boundary_fields() -> JsonDict:
    return {
        "scheduler_completed_is_scientific_success": False,
        "parser_success_is_scientific_success": False,
        "result_qualification_is_scientific_success": False,
        "content_is_claim_evidence": False,
        "publication_ready": False,
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
    }


def lifecycle_mcp_acceptance_gap(
    *,
    engine: str,
    lifecycle_stage: str,
    missing_tool_or_gate: str,
    required_behavior: str,
    candidate_test: str,
) -> JsonDict:
    return {
        "gap_type": "mcp_acceptance_gap",
        "engine": engine,
        "lifecycle_stage": lifecycle_stage,
        "missing_tool_or_gate": missing_tool_or_gate,
        "required_behavior": required_behavior,
        "candidate_test": candidate_test,
    }


def lifecycle_planned_response(
    *,
    engine: str,
    action: str,
    target_tool: JsonDict,
    status: str = "planned",
    extra: JsonDict | None = None,
) -> JsonDict:
    return {
        "status": status,
        "schema_version": f"chem_compute_real_run_{action}.v1",
        "engine": engine,
        "action": action,
        "target_tool": target_tool,
        "side_effects_executed": False,
        "mutating_side_effects_executed": False,
        **lifecycle_boundary_fields(),
        **(extra or {}),
    }


def lifecycle_delegate_tool(
    *,
    server: str,
    tool: str,
    arguments: JsonDict,
) -> JsonDict:
    delegated_arguments = dict(arguments)
    requested_mode = delegated_arguments.pop("execution_mode", None)
    mode = normalize_execution_mode(
        requested_mode,
        default=active_execution_mode() or configured_execution_mode(),
    )
    with internal_execution_scope():
        delegated = chem_compute_call_tool(
            {
                "server": server,
                "tool": tool,
                "arguments": delegated_arguments,
                "execution_mode": mode.value,
            }
        )
    return {
        "server": delegated.get("server", server),
        "tool": delegated.get("canonical_tool") or tool,
        "requested_tool": delegated.get("requested_tool", tool),
        "canonical_tool": delegated.get("canonical_tool"),
        "call_status": delegated.get("call_status"),
        "result_status": delegated.get("result_status"),
        "error": delegated.get("error"),
        "result": delegated.get("result"),
    }


def lifecycle_result_response(
    *,
    engine: str,
    action: str,
    target_tool: JsonDict,
    delegated: JsonDict,
    extra: JsonDict | None = None,
) -> JsonDict:
    call_status = delegated.get("call_status")
    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    result_status = result.get("status") if isinstance(result, dict) else None
    target_result_status = result_status or delegated.get("result_status")
    result_status_text = str(target_result_status or "").lower()
    if call_status != "ok" or result_status_text in {
        "block",
        "blocked",
        "error",
        "failed",
        "rejected",
    }:
        status = "BLOCK"
    elif result_status_text in {"review", "warn", "warning"}:
        status = "REVIEW"
    else:
        status = "ok"
    return {
        "status": status,
        "schema_version": f"chem_compute_real_run_{action}.v1",
        "engine": engine,
        "action": action,
        "target_tool": target_tool,
        "result": delegated.get("result"),
        "target_call_status": call_status,
        "target_result_status": target_result_status,
        "target_error": delegated.get("error"),
        "side_effects_executed": False,
        "mutating_side_effects_executed": False,
        **lifecycle_boundary_fields(),
        **(extra or {}),
    }


def lifecycle_target_result_is_blocking(*, call_status: object, result_status: object) -> bool:
    return call_status != "ok" or str(result_status or "").lower() in {
        "block",
        "blocked",
        "error",
        "failed",
        "rejected",
    }


def lifecycle_qualification_response(
    *,
    engine: str,
    target_tool: JsonDict,
    delegated: JsonDict,
    extra: JsonDict | None = None,
) -> JsonDict:
    response = lifecycle_result_response(
        engine=engine,
        action="qualify",
        target_tool=target_tool,
        delegated=delegated,
        extra=extra,
    )
    result = response.get("result") if isinstance(response.get("result"), dict) else {}
    result_status = result.get("status") if isinstance(result, dict) else None
    gate = result.get("result_qualification") if isinstance(result, dict) else None
    gate_status = gate.get("status") if isinstance(gate, dict) else None
    blockers = result.get("blockers") if isinstance(result.get("blockers"), list) else []
    if isinstance(gate, dict) and isinstance(gate.get("blockers"), list):
        blockers = [*blockers, *gate["blockers"]]

    status_markers = {
        str(marker).lower()
        for marker in [response.get("target_call_status"), result_status, gate_status]
        if marker is not None
    }
    if response.get("target_call_status") != "ok" or status_markers & {
        "rejected",
        "block",
        "blocked",
        "fail",
        "failed",
        "error",
    }:
        response["status"] = "BLOCK"
    elif status_markers & {"review", "warn", "warning"}:
        response["status"] = "REVIEW"
    elif not status_markers & {"accepted", "pass", "ok"}:
        response["status"] = "REVIEW"
        blockers = [*blockers, "qualification_status_unknown"]

    response["qualification_status"] = result_status or gate_status
    response["qualification_gate_status"] = gate_status
    response["qualification_blockers"] = sorted({str(item) for item in blockers})
    response["result_qualification_is_scientific_success"] = False
    response["claim_release_performed"] = False
    return response


def lifecycle_qualification_missing_input_response(
    *,
    engine: str,
    target_tool: JsonDict,
    missing_input_options: list[str],
) -> JsonDict:
    return lifecycle_planned_response(
        engine=engine,
        action="qualify",
        target_tool=target_tool,
        status="BLOCK",
        extra={
            "blockers": ["qualification_required_input_missing"],
            "missing_input_options": missing_input_options,
            "qualification_input_evidence_required": True,
            "result_qualification_is_scientific_success": False,
            "claim_release_performed": False,
            "gap": lifecycle_mcp_acceptance_gap(
                engine=engine,
                lifecycle_stage="qualified",
                missing_tool_or_gate="qualification_input_evidence",
                required_behavior=(
                    "Qualify only after collected output evidence, parsed result evidence, "
                    "or explicit gate input is provided; do not delegate empty qualification "
                    "requests to engine gates."
                ),
                candidate_test=(
                    "test_compute_router_real_run_qualify_without_result_evidence_does_not_delegate"
                ),
            ),
        },
    )


PROJECT_FACADE_CONTRACT_VERSION = "chem.mcp.project-facade.v1"
_PROJECT_SCIENTIFIC_WARNING_CODES = frozenset(
    {
        "force_not_converged",
        "force_nonconverged",
        "energy_not_converged",
        "electronic_not_converged",
        "imaginary_frequency",
        "imaginary_frequencies",
        "imaginary_mode",
        "md_sampling_insufficient",
        "trajectory_sampling_not_qualified",
        "thermodynamic_convergence_not_evaluated",
        "diffusion_or_other_observable_not_claim_ready",
        "sampling_insufficient",
        "autocorrelation_insufficient",
        "uncertainty_high",
        "mlip_extrapolation",
        "mlip_out_of_domain",
        "structure_distance_risk",
        "structure_distance_warning",
        "gaussian_normal_termination_missing",
        "gaussian_error_termination",
        "gaussian_failure_marker",
        "gaussian_imaginary_frequencies",
        "gaussian_thermochemistry_unavailable",
        "gaussian_thermochemistry_incomplete",
        "gaussian_route_metadata_missing",
        "gaussian_parser_warning",
        "vasp_output_incomplete",
        "vasp_output_missing",
        "vasp_parser_warning",
        "vasp_not_converged",
        "vasp_electronic_not_converged",
        "vasp_runtime_error",
        "vasp_contcar_missing",
        "vasp_energy_missing",
        "vasp_force_missing",
        "vasp_vasprun_missing",
    }
)
_PROJECT_FACADE_REFERENCE_FIELDS = (
    "system_asset_ref",
    "topology_ref",
    "coordinate_ref",
    "force_field_ref",
    "box_ref",
    "backend_profile_ref",
    "trajectory_ref",
    "weight_ref",
)
_PROJECT_FACADE_READ_ONLY_SOURCE_FIELDS = frozenset(
    {
        *_PROJECT_FACADE_REFERENCE_FIELDS,
        "analysis_index_path",
        "analysis_source_path",
        "log_path",
        "poscar_path",
        "structure_path",
        "vasp_output_dir",
    }
)
_PROJECT_FACADE_PATH_SUFFIXES = frozenset(
    {".cif", ".dcd", ".gro", ".json", ".pdb", ".pt", ".pth", ".psf", ".top", ".yaml", ".yml"}
)


def _project_facade_is_logical_reference(value: str) -> bool:
    """Keep typed artifact refs opaque while treating filesystem paths locally."""

    if re.match(r"^[A-Za-z]:[\\/]", value):
        return False
    return re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", value) is not None


def _project_facade_reference_is_path(field: str, value: str) -> bool:
    if _project_facade_is_logical_reference(value):
        return False
    return (
        value.startswith((".", "/", "\\"))
        or "/" in value
        or "\\" in value
        or Path(value).suffix.lower() in _PROJECT_FACADE_PATH_SUFFIXES
    )


def _project_facade_project_and_task(
    arguments: JsonDict,
) -> tuple[Path | None, str | None, Path | None, JsonDict | None]:
    """Resolve the user-facing project identity from the request or current workspace."""

    project_value = (
        optional_string(arguments.get("project_root"))
        or optional_string(os.environ.get("CHEM_COMPUTE_PROJECT_ROOT"))
        or str(Path.cwd())
    )
    task_id = optional_string(arguments.get("task_id")) or optional_string(arguments.get("task"))
    if not task_id:
        return (
            None,
            None,
            None,
            {
                "status": "blocked",
                "blockers": ["task_id_required"],
                "message": "请提供这个计算项目中的任务名称。",
            },
        )
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", task_id):
        return (
            None,
            task_id,
            None,
            {
                "status": "blocked",
                "blockers": ["task_id_invalid"],
                "message": "任务名称只能包含字母、数字、点、下划线和短横线, 且不能包含路径分隔符。",
            },
        )
    try:
        project_root = resolve_project_root(project_value)
    except AuthorizationTicketRootPolicyError as exc:
        return (
            None,
            task_id,
            None,
            {
                "status": "blocked",
                "blockers": [str(getattr(exc, "code", "project_root_invalid"))],
                "message": str(exc),
            },
        )
    workdir_value = optional_string(arguments.get("workdir"))
    if workdir_value:
        workdir = Path(workdir_value).expanduser()
        if ".." in workdir.parts:
            return (
                project_root,
                task_id,
                workdir,
                {
                    "status": "blocked",
                    "blockers": ["workdir_parent_traversal_forbidden"],
                    "message": "任务目录不能包含父目录遍历。",
                },
            )
        if not workdir.is_absolute():
            workdir = project_root / workdir
    else:
        workdir = project_root / ".chem-compute" / "tasks" / task_id
    workdir = workdir.resolve(strict=False)
    if not workdir.is_relative_to(project_root):
        return (
            project_root,
            task_id,
            workdir,
            {
                "status": "blocked",
                "blockers": ["workdir_outside_project"],
                "message": "任务目录必须位于当前项目目录内, 不能越界写入其他项目。",
            },
        )
    return project_root, task_id, workdir, None


def _project_facade_resolve_local_path(
    value: object,
    *,
    project_root: Path,
    field: str,
    allow_external_source: bool = False,
) -> tuple[Path | None, JsonDict | None]:
    """Resolve a project path or an explicitly selected read-only source."""

    text = optional_string(value)
    if not text:
        return None, None
    if os.name == "nt" and text.startswith("/") and not Path(text).is_absolute():
        return None, {
            "status": "blocked",
            "blockers": [f"{field}_posix_path_forbidden"],
            "message": f"{field} 不能把远端 POSIX 绝对路径当作本机 Windows 路径。",
        }
    path = Path(text).expanduser()
    if ".." in path.parts:
        return None, {
            "status": "blocked",
            "blockers": [f"{field}_parent_traversal_forbidden"],
            "message": f"{field} 不能包含父目录遍历。",
        }
    if not path.is_absolute():
        path = project_root / path
    path = path.resolve(strict=False)
    if not path.is_relative_to(project_root) and not allow_external_source:
        return None, {
            "status": "blocked",
            "blockers": [f"{field}_outside_project"],
            "message": f"{field} 的写入或项目产物路径必须位于当前项目目录内。",
        }
    return path, None


def _project_facade_normalize_local_arguments(
    arguments: JsonDict,
    *,
    project_root: Path,
    backend: str,
) -> tuple[JsonDict, JsonDict | None]:
    """Normalize local input paths while leaving remote POSIX paths untouched."""

    normalized = dict(arguments)
    path_fields = (
        "manifest_path",
        "structure_path",
        "campaign_root",
        "local_dir",
        "local_bundle_dir",
        "remote_workdir",
        "analysis_source_path",
        "analysis_index_path",
        "log_path",
        "vasp_output_dir",
        *_PROJECT_FACADE_REFERENCE_FIELDS,
    )
    remote_path_fields = (
        frozenset(
            {
                "campaign_root",
                "remote_workdir",
                "analysis_source_path",
                "analysis_index_path",
                "log_path",
            }
        )
        if backend != "local"
        else frozenset()
    )

    def normalize_fields(
        values: object,
        fields: tuple[str, ...],
        *,
        remote_fields: frozenset[str] = frozenset(),
    ) -> tuple[dict[str, object] | None, JsonDict | None]:
        if not isinstance(values, dict):
            return None, None
        result = dict(values)
        for field in fields:
            value = optional_string(result.get(field))
            if (
                field in _PROJECT_FACADE_REFERENCE_FIELDS
                and value
                and not _project_facade_reference_is_path(field, value)
            ):
                continue
            if field == "manifest_path" and backend != "local" and value and value.startswith("/"):
                if "\\" in value:
                    return None, {
                        "status": "blocked",
                        "blockers": [f"{field}_posix_path_forbidden"],
                        "message": f"{field} 的远端 POSIX 路径不能包含反斜杠。",
                    }
                if ".." in PurePosixPath(value).parts:
                    return None, {
                        "status": "blocked",
                        "blockers": [f"{field}_parent_traversal_forbidden"],
                        "message": f"{field} 不能包含父目录遍历。",
                    }
                continue
            if field in remote_fields:
                if value and "\\" in value:
                    return None, {
                        "status": "blocked",
                        "blockers": [f"{field}_posix_path_forbidden"],
                        "message": f"{field} 必须是没有反斜杠的远端 POSIX 路径。",
                    }
                if value and ".." in PurePosixPath(value).parts:
                    return None, {
                        "status": "blocked",
                        "blockers": [f"{field}_parent_traversal_forbidden"],
                        "message": f"{field} 不能包含父目录遍历。",
                    }
                if field in {"remote_workdir", "campaign_root"}:
                    if value and not PurePosixPath(value).is_absolute():
                        return None, {
                            "status": "blocked",
                            "blockers": [f"{field}_absolute_required"],
                            "message": f"{field} 必须是绝对远端 POSIX 路径。",
                        }
                    continue
                if value and value.startswith("/"):
                    if "\\" in value:
                        return None, {
                            "status": "blocked",
                            "blockers": [f"{field}_posix_path_forbidden"],
                            "message": f"{field} 的远端 POSIX 路径不能包含反斜杠。",
                        }
                    if ".." in PurePosixPath(value).parts:
                        return None, {
                            "status": "blocked",
                            "blockers": [f"{field}_parent_traversal_forbidden"],
                            "message": f"{field} 不能包含父目录遍历。",
                        }
                    continue
                if field in {"analysis_source_path", "analysis_index_path"}:
                    continue
            path, error = _project_facade_resolve_local_path(
                result.get(field),
                project_root=project_root,
                field=field,
                allow_external_source=field in _PROJECT_FACADE_READ_ONLY_SOURCE_FIELDS,
            )
            if error is not None:
                return None, error
            if path is not None:
                result[field] = str(path)
        return result, None

    top_level, error = normalize_fields(normalized, path_fields, remote_fields=remote_path_fields)
    if error is not None:
        return normalized, error
    if top_level is not None:
        normalized = top_level

    nested_path_fields = {
        "preflight_arguments": (*path_fields, "potcar_path"),
        "submit_arguments": path_fields,
        "collect_arguments": path_fields,
        "analyze_arguments": path_fields,
        "input_bundle_arguments": ("poscar_path", "potcar_path", "structure_path"),
        "materialize_arguments": ("manifest_path", "local_bundle_dir"),
    }
    for nested_key, fields in nested_path_fields.items():
        nested, error = normalize_fields(
            normalized.get(nested_key),
            fields,
            remote_fields=(
                remote_path_fields
                if nested_key
                in {
                    "preflight_arguments",
                    "submit_arguments",
                    "collect_arguments",
                    "analyze_arguments",
                }
                else frozenset()
            ),
        )
        if error is not None:
            return normalized, error
        if nested is not None:
            normalized[nested_key] = nested
    return normalized, None


def _project_facade_remote_ml_manifest_error(
    arguments: JsonDict,
    *,
    backend: str,
    action: str,
) -> JsonDict | None:
    """Reject ambiguous manifest paths before remote ML calls."""

    if str(backend).lower() == "local":
        return None
    manifest_value: object = arguments.get("manifest_path")
    nested_key = f"{action}_arguments"
    if action in {"submit", "collect"} and isinstance(arguments.get(nested_key), dict):
        nested = arguments[nested_key]
        if "manifest_path" in nested:
            manifest_value = nested["manifest_path"]
    manifest_path = optional_string(manifest_value)
    if not manifest_path:
        return None
    if "\\" in manifest_path:
        return {
            "status": "blocked",
            "blockers": ["manifest_path_posix_path_forbidden"],
            "message": "远端 ML manifest_path 必须使用不含反斜杠的 POSIX 路径。",
        }
    pure_path = PurePosixPath(manifest_path)
    if ".." in pure_path.parts:
        return {
            "status": "blocked",
            "blockers": ["manifest_path_parent_traversal_forbidden"],
            "message": "远端 ML manifest_path 不能包含父目录遍历。",
        }
    if not pure_path.is_absolute():
        return {
            "status": "blocked",
            "blockers": ["manifest_path_absolute_required"],
            "message": "远端 ML manifest_path 必须是绝对 POSIX 路径。",
        }
    return None


def _project_facade_nested_arguments(
    arguments: JsonDict,
    *,
    key: str,
    task_id: str,
) -> JsonDict:
    """Merge user-friendly parameter/resource aliases into target arguments."""

    nested = dict(arguments.get(key) or {}) if isinstance(arguments.get(key), dict) else {}
    # Preserve user-facing aliases in the delegated payload. Dropping them at
    # this boundary makes a request look accepted while losing its inputs.
    for field in ("parameters", "resources", "task_id"):
        if field in arguments and field not in nested:
            nested[field] = arguments[field]
    # The facade owns the project task identity.  A nested payload may carry
    # engine-specific values, but it must not redirect the lifecycle record to
    # another task.
    nested["task_id"] = task_id
    nested.setdefault("logical_task_id", arguments.get("logical_task_id") or task_id)
    return nested


def _project_facade_compose_arguments(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
    nested_key: str | None = None,
) -> tuple[JsonDict, JsonDict | None]:
    """Compose facade input without allowing nested values to override context."""

    normalized, error = _project_facade_normalize_local_arguments(
        arguments,
        project_root=project_root,
        backend=backend,
    )
    if error is not None:
        return normalized, error
    composed = dict(normalized)
    # Establish the facade-owned lifecycle context before merging any nested
    # payload so nested values cannot replace the resolved project identity.
    composed["project_root"] = str(project_root)
    composed["workdir"] = str(workdir)
    composed["backend"] = backend
    composed["task_id"] = task_id
    composed["logical_task_id"] = optional_string(normalized.get("logical_task_id")) or task_id
    if nested_key:
        nested_values = _project_facade_nested_arguments(
            normalized,
            key=nested_key,
            task_id=task_id,
        )
        # Nested payloads may override scientific/resource aliases, while
        # lifecycle context stays bound to the facade-selected project/task.
        for key, value in nested_values.items():
            if key in _LIFECYCLE_PROTECTED_CONTEXT_FIELDS and key in composed:
                continue
            composed[key] = value
        nested_payload = dict(normalized.get(nested_key) or {})
        for field in ("parameters", "resources", "task_id", "logical_task_id"):
            if field in nested_values:
                nested_payload[field] = nested_values[field]
        for field in _LIFECYCLE_PROTECTED_CONTEXT_FIELDS:
            if field in composed and composed[field] is not None:
                nested_payload[field] = composed[field]
        composed[nested_key] = nested_payload
    return composed, None


def _project_facade_remote_lease_block(
    arguments: JsonDict,
    *,
    project_root: Path,
    engine: str,
    operation: str,
    remote_paths: list[str],
) -> JsonDict | None:
    """Require a real project lease only at a remote mutating boundary."""

    if str(arguments.get("backend") or "remote").lower() == "local":
        return None
    if operation == "collect" and arguments.get("dry_run") is True:
        return None
    if arguments.get("execute") is not True:
        return None
    checked = validate_project_lease_scope(
        {**arguments, "project_root": str(project_root)},
        target=optional_string(arguments.get("target")),
        engine=engine,
        operation=operation,
        remote_paths=remote_paths,
    )
    if checked.get("status") == "authorized":
        return None
    return {
        "status": "blocked",
        "blockers": list(checked.get("blockers") or ["project_lease_required"]),
        "message": (
            "首次远端写入前请为本项目设置一次远端范围。后续 MCP 会自动复用。每次调用无需填写内部票据。"
        ),
        "authorization": checked,
    }


def _project_facade_engine_call(
    *,
    engine: str,
    action: str,
    arguments: JsonDict,
) -> JsonDict:
    """Use the narrowest existing domain operation for MD/ML project calls."""

    if engine == "structure":
        if action == "prepare":
            call_arguments = lifecycle_filtered_target_arguments(
                server="structure",
                tool="structure_scientific_preflight_by_task_family",
                arguments=arguments,
                nested_key="preflight_arguments",
            )
            structure_path = optional_string(call_arguments.get("structure_path"))
            if structure_path and optional_string(call_arguments.get("task_family")):
                return lifecycle_delegate_tool(
                    server="structure",
                    tool="structure_scientific_preflight_by_task_family",
                    arguments=call_arguments,
                )
            return lifecycle_delegate_tool(
                server="structure",
                tool="structure_profile",
                arguments={},
            )
        if action == "status":
            return lifecycle_delegate_tool(
                server="structure", tool="structure_profile", arguments={}
            )
        return {
            "status": "blocked",
            "blockers": ["structure_execution_entry_not_available"],
            "warnings": [
                "结构入口只提供建模、预检和来源探测; 当前 facade 不伪造远端提交或收集成功。"
            ],
        }

    if engine == "md":
        if action == "prepare":
            if (
                optional_string(arguments.get("tpr_path"))
                and normalize_execution_mode(
                    arguments.get("execution_mode"),
                    default=active_execution_mode() or configured_execution_mode(),
                )
                is not ExecutionMode.CONTROLLED
            ):
                # Reuse the actual submission checks without any remote access or
                # mutation. A prepared TPR does not need the research object chain.
                return _project_facade_engine_call(
                    engine="md", action="submit", arguments={**arguments, "execute": False}
                )
            call_arguments = lifecycle_filtered_target_arguments(
                server="md-engine",
                tool="md_system_preflight",
                arguments=arguments,
                nested_key="preflight_arguments",
            )
            return lifecycle_delegate_tool(
                server="md-engine", tool="md_system_preflight", arguments=call_arguments
            )
        if action == "status":
            if optional_string(arguments.get("remote_workdir")) and (
                arguments.get("job_id") or arguments.get("job_ids")
            ):
                return lifecycle_delegate_tool(
                    server="md-engine",
                    tool="md_engine_gromacs_run",
                    arguments=_project_facade_md_gromacs_arguments(arguments, operation="status"),
                )
            return lifecycle_delegate_tool(
                server="md-engine", tool="md_engine_profile", arguments={}
            )
        if action == "analyze":
            backend = str(arguments.get("backend") or "remote").strip().lower()
            if backend == "local":
                return {
                    "status": "blocked",
                    "blockers": ["md_gromacs_remote_backend_required"],
                    "warnings": ["GROMACS 分析只调用集群软件, 不在本机安装或执行 GROMACS。"],
                }
            if backend not in {"remote", "gromacs", "gromacs-slurm", "gromacs_slurm"}:
                return {
                    "status": "blocked",
                    "blockers": ["md_gromacs_backend_required"],
                    "warnings": ["当前已接入的 MD 分析后端是集群 GROMACS; 其他后端需单独适配。"],
                }
            call_arguments = _project_facade_md_gromacs_arguments(arguments, operation="analyze")
            missing_blockers = []
            for field, blocker in (
                ("remote_workdir", "remote_workdir_required"),
                ("analysis_kind", "gromacs_analysis_kind_required"),
                ("analysis_source_path", "gromacs_analysis_source_required"),
                ("analysis_output_name", "gromacs_analysis_output_name_invalid"),
                ("analysis_selection", "gromacs_analysis_selection_invalid"),
            ):
                if not optional_string(call_arguments.get(field)):
                    missing_blockers.append(blocker)
            if missing_blockers:
                return {
                    "status": "blocked",
                    "blockers": missing_blockers,
                    "warnings": ["GROMACS 分析需要明确远端输入、输出和选择项。"],
                }
            return lifecycle_delegate_tool(
                server="md-engine",
                tool="md_engine_gromacs_run",
                arguments=call_arguments,
            )
        backend = str(arguments.get("backend") or "remote").strip().lower()
        if backend == "local":
            return {
                "status": "blocked",
                "blockers": ["md_gromacs_remote_backend_required"],
                "warnings": ["GROMACS 运行入口只调用集群软件, 不在本机安装或执行 GROMACS。"],
            }
        if backend not in {"remote", "gromacs", "gromacs-slurm", "gromacs_slurm"}:
            return {
                "status": "blocked",
                "blockers": ["md_gromacs_backend_required"],
                "warnings": ["当前已接入的 MD 远程后端是集群 GROMACS; 其他后端需单独适配。"],
            }
        call_arguments = _project_facade_md_gromacs_arguments(arguments, operation=action)
        missing_blockers = []
        if not optional_string(call_arguments.get("remote_workdir")):
            missing_blockers.append("remote_workdir_required")
        if action in {"submit", "collect"} and not optional_string(call_arguments.get("tpr_path")):
            missing_blockers.append("gromacs_tpr_path_required")
        if missing_blockers:
            return {
                "status": "blocked",
                "blockers": missing_blockers,
                "warnings": ["GROMACS 远端入口需要明确的集群工作目录和已生成的 .tpr 输入文件。"],
            }
        return lifecycle_delegate_tool(
            server="md-engine",
            tool="md_engine_gromacs_run",
            arguments=call_arguments,
        )
    if engine == "ml":
        if action == "prepare":
            call_arguments = lifecycle_filtered_target_arguments(
                server="mlip",
                tool="mlip_runtime_profile",
                arguments=arguments,
                nested_key="preflight_arguments",
            )
            return lifecycle_delegate_tool(
                server="mlip", tool="mlip_runtime_profile", arguments=call_arguments
            )
        if action == "status":
            tool = "mlip_batch_status" if arguments.get("manifest_path") else "mlip_runtime_profile"
            call_arguments = (
                {"manifest_path": arguments["manifest_path"], "target": arguments.get("target")}
                if tool == "mlip_batch_status"
                else {"target": arguments.get("target")}
            )
            return lifecycle_delegate_tool(server="mlip", tool=tool, arguments=call_arguments)
        if action in {"submit", "collect"}:
            tool = "mlip_submit_batch" if action == "submit" else "mlip_collect_batch_results"
            manifest_path = optional_string(arguments.get("manifest_path"))
            if not manifest_path:
                return {
                    "status": "blocked",
                    "blockers": ["mlip_manifest_path_required"],
                    "warnings": [
                        "ML 批处理入口需要已生成的 manifest 文件, 没有伪造提交或收集成功。"
                    ],
                }
            call_arguments = {
                "manifest_path": manifest_path,
                "target": arguments.get("target"),
                "dry_run": _project_facade_dry_run(arguments),
            }
            for key in ("parameters", "resources", "task_id"):
                if arguments.get(key) is not None:
                    call_arguments[key] = arguments[key]
            for key in ("authorization_ticket", "authorization_ticket_path", "timeout_seconds"):
                if arguments.get(key) is not None:
                    call_arguments[key] = arguments[key]
            return lifecycle_delegate_tool(
                server="mlip",
                tool=tool,
                arguments=call_arguments,
            )
    return {
        "status": "blocked",
        "blockers": ["backend_not_configured"],
        "warnings": [f"项目级入口暂未接入 {engine} 后端; 没有伪造成功结果。"],
    }


def _project_facade_md_gromacs_arguments(arguments: JsonDict, *, operation: str) -> JsonDict:
    nested_key = {
        "submit": "submit_arguments",
        "collect": "collect_arguments",
        "analyze": "analyze_arguments",
    }.get(operation)
    nested = arguments.get(nested_key) if nested_key else None
    nested_values = nested if isinstance(nested, dict) else {}

    def value(name: str, default: object = None) -> object:
        if name in nested_values and nested_values[name] is not None:
            return nested_values[name]
        return arguments.get(name, default)

    job_ids = arguments.get("job_ids")
    job_id = value("job_id")
    if not job_id and isinstance(job_ids, list) and job_ids:
        job_id = job_ids[0]
    result: JsonDict = {
        "operation": operation,
        "target": value("target"),
        "remote_workdir": value("remote_workdir"),
        "remote_root": value("remote_root"),
        "tpr_path": value("tpr_path"),
        "deffnm": value("deffnm"),
        "job_name": value("job_name"),
        "module": value("module"),
        "executable": value("executable"),
        "runtime_prefix": value("runtime_prefix"),
        "job_id": job_id,
        "resources": value("resources", {}),
        "artifact_names": value("artifact_names", []),
        "authorization_ticket_path": value("authorization_ticket_path"),
        "execute": bool(arguments.get("execute", False)),
        "run_id": value("run_id"),
        "timeout_seconds": value("timeout_seconds"),
        "analysis_kind": value("analysis_kind"),
        "analysis_source_path": value("analysis_source_path"),
        "analysis_output_name": value("analysis_output_name"),
        "analysis_selection": value("analysis_selection"),
        "analysis_index_path": value("analysis_index_path"),
        **{
            key: value(key)
            for key in (GromacsRdfParameters.model_fields | GromacsMsdParameters.model_fields)
            if key != "analysis_selection"
        },
        "execution_mode": (
            active_execution_mode()
            or normalize_execution_mode(
                arguments.get("execution_mode"), default=configured_execution_mode()
            )
        ).value,
    }
    return {key: item for key, item in result.items() if item is not None}


def _project_facade_collect_gromacs_artifacts(
    delegated: JsonDict,
    *,
    arguments: JsonDict,
    project_root: Path,
    local_dir: Path,
    remote_workdir: str,
) -> tuple[JsonDict, JsonDict, JsonDict]:
    """Transfer the engine-declared GROMACS outputs through the shared boundary."""

    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    manifest = result.get("artifact_manifest") if isinstance(result, dict) else {}
    present = manifest.get("present") if isinstance(manifest, dict) else []
    expected = [str(item) for item in arguments.get("artifact_names") or []]
    if not expected:
        expected = [
            str(item)
            for item in (manifest.get("expected") if isinstance(manifest, dict) else []) or []
        ]
    if not expected:
        expected = [
            str(item.get("name"))
            for item in present
            if isinstance(item, dict) and optional_string(item.get("name"))
        ]
    expected_set = set(expected)
    blockers = [
        str(item) for item in (result.get("blockers") if isinstance(result, dict) else []) or []
    ]
    collected: list[JsonDict] = []
    transfer_results: list[JsonDict] = []

    if not isinstance(present, list):
        present = []
        blockers.append("gromacs_artifact_manifest_invalid")
    if present:
        local_dir.mkdir(parents=True, exist_ok=True)
    for item in present:
        if not isinstance(item, dict):
            blockers.append("gromacs_artifact_manifest_invalid")
            continue
        name = optional_string(item.get("name"))
        remote_path = optional_string(item.get("remote_path"))
        remote_sha256 = optional_string(item.get("remote_sha256"))
        if (
            not name
            or invalid_remote_artifact_pattern(name)
            or PurePosixPath(name).name != name
            or name not in expected_set
        ):
            blockers.append("gromacs_artifact_not_declared")
            continue
        if not remote_path:
            remote_path = posixpath.join(remote_workdir, name)
        if not remote_path_under(remote_path, remote_workdir):
            blockers.append("gromacs_remote_artifact_outside_workdir")
            continue
        if not remote_sha256 or re.fullmatch(r"[0-9a-fA-F]{64}", remote_sha256) is None:
            blockers.append("gromacs_remote_hash_invalid")
            continue
        local_path = (local_dir / name).resolve(strict=False)
        if not local_path.is_relative_to(local_dir) or not local_path.is_relative_to(project_root):
            blockers.append("gromacs_local_artifact_outside_project")
            continue
        if local_path.exists():
            blockers.append("gromacs_local_artifact_exists")
            continue
        transfer = remote_transfer_get(
            {
                "target": arguments.get("target"),
                "remote_path": remote_path,
                "local_path": str(local_path),
                "allowed_local_root": str(local_dir),
                "method": "scp",
                "create_parents": True,
                "timeout_seconds": arguments.get("timeout_seconds") or 600,
                "expected_outputs": [str(local_path)],
                "remote_root": optional_string(arguments.get("remote_root")),
            }
        )
        transfer_results.append(transfer)
        transfer_status = str(transfer.get("status") or "").lower()
        if transfer_status not in {"completed", "ok"} or not local_path.is_file():
            blockers.append("gromacs_artifact_transfer_failed")
            continue
        local_sha256 = file_sha256(local_path)
        if local_sha256.lower() != remote_sha256.lower():
            blockers.append("gromacs_artifact_hash_mismatch")
        collected.append(
            {
                "name": name,
                "remote_path": remote_path,
                "local_path": str(local_path),
                "remote_sha256": remote_sha256.lower(),
                "local_sha256": local_sha256,
                "size": local_path.stat().st_size,
                "transfer_status": transfer_status,
            }
        )

    missing = [
        str(item) for item in (manifest.get("missing") if isinstance(manifest, dict) else []) or []
    ]
    collected_names = {str(item.get("name")) for item in collected}
    missing_expected = sorted(expected_set - collected_names)
    for name in missing_expected:
        if name not in missing:
            missing.append(name)
    if missing_expected:
        blockers.append("gromacs_expected_artifact_missing")
    collection_status = (
        "completed"
        if not blockers and len(collected) == len(expected_set)
        else "partial"
        if collected
        else "failed"
    )
    collection = {
        "collection_status": collection_status,
        "expected": expected,
        "missing": missing,
        "artifacts": collected,
        "transfers": transfer_results,
        "local_dir": str(local_dir),
        "remote_workdir": remote_workdir,
        "hash_verification": "sha256",
    }
    analysis_handoff = _project_facade_gromacs_analysis_handoff(
        collected,
        collection_status=collection_status,
        scientific_warnings=list(result.get("scientific_warnings") or [])
        if isinstance(result, dict)
        else [],
    )
    updated_result = {
        **result,
        "status": "BLOCK" if blockers else result.get("status", "ok"),
        "blockers": sorted(set(blockers)),
        "gromacs_collection": collection,
        "analysis_handoff": analysis_handoff,
        "side_effects_executed": bool(collected or transfer_results),
    }
    updated_delegated = {
        **delegated,
        "status": "blocked" if blockers else delegated.get("status", "ok"),
        "result_status": "blocked" if blockers else delegated.get("result_status", "ok"),
        "result": updated_result,
        "side_effects_executed": bool(collected or transfer_results),
        "mutating_side_effects_executed": False,
    }
    return updated_delegated, collection, analysis_handoff


def _project_facade_gromacs_analysis_handoff(
    artifacts: list[JsonDict],
    *,
    collection_status: str,
    scientific_warnings: list[str],
) -> JsonDict:
    trajectory_paths: list[str] = []
    energy_paths: list[str] = []
    log_paths: list[str] = []
    structure_paths: list[str] = []
    for artifact in artifacts:
        name = str(artifact.get("name") or "").lower()
        path = str(artifact.get("local_path") or "")
        if name.endswith((".xtc", ".trr", ".dcd")):
            trajectory_paths.append(path)
        elif name.endswith(".edr"):
            energy_paths.append(path)
        elif name.endswith((".log", ".out", ".err")):
            log_paths.append(path)
        elif name.endswith((".gro", ".pdb")):
            structure_paths.append(path)
    return {
        "status": "ready" if trajectory_paths or energy_paths else "not_ready",
        "collection_status": collection_status,
        "trajectory_paths": trajectory_paths,
        "energy_paths": energy_paths,
        "log_paths": log_paths,
        "structure_paths": structure_paths,
        "next_steps": [
            "index_collected_trajectory",
            "summarize_collected_energy",
            "review_sampling_and_convergence",
        ],
        "analysis_tools": [
            "md_analysis_energy_table",
            "md_analysis_diffusion_from_msd",
        ],
        "scientific_warnings": sorted(set(scientific_warnings)),
        "qualification_ceiling": "engineering_validation",
        "scientific_claims_released": False,
    }


def _project_facade_dry_run(arguments: JsonDict) -> bool:
    """Keep explicit dry-run requests while deriving the default from execute."""

    if arguments.get("dry_run") is not None:
        return bool(arguments["dry_run"])
    return arguments.get("execute") is not True


def _project_facade_result_payload(delegated: JsonDict) -> JsonDict:
    result = delegated.get("result")
    return result if isinstance(result, dict) else {}


def _project_facade_delegated_blocked(delegated: JsonDict) -> bool:
    result = _project_facade_result_payload(delegated)
    status = str(delegated.get("status") or result.get("status") or "").lower()
    return delegated.get("call_status") not in {None, "ok"} or status in {
        "block",
        "blocked",
        "error",
        "failed",
        "rejected",
    }


def _project_facade_vasp_prepare(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
    target: str | None,
) -> tuple[JsonDict, JsonDict, JsonDict | None]:
    """Run optional local input preparation, staging, readback, then preflight."""

    remote_input_sources = dict(arguments.get("remote_input_sources") or {})
    nested_preflight = (
        dict(arguments.get("preflight_arguments"))
        if isinstance(arguments.get("preflight_arguments"), dict)
        else {}
    )
    input_bundle_arguments = (
        dict(arguments.get("input_bundle_arguments"))
        if isinstance(arguments.get("input_bundle_arguments"), dict)
        else {}
    )
    compile_fields = {
        "poscar_path",
        "potcar_path",
        "kpoints_strategy",
        "kpoints",
        "line_path",
        "incar_overrides",
    }
    if not input_bundle_arguments:
        input_bundle_arguments = {
            key: nested_preflight[key] for key in compile_fields if key in nested_preflight
        }

    local_bundle_value = optional_string(arguments.get("local_bundle_dir"))
    if not local_bundle_value:
        local_bundle_value = optional_string(input_bundle_arguments.get("workdir"))
    local_bundle_path, local_bundle_error = _project_facade_resolve_local_path(
        local_bundle_value or str(workdir), project_root=project_root, field="local_bundle_dir"
    )
    if local_bundle_error is not None or local_bundle_path is None:
        return (
            {"status": "blocked", **(local_bundle_error or {})},
            {"execution_order": []},
            None,
        )

    explicit_local_poscar = optional_string(
        input_bundle_arguments.get("poscar_path")
    ) or optional_string(nested_preflight.get("poscar_path"))
    local_poscar_exists = (local_bundle_path / "POSCAR").is_file() and not (
        local_bundle_path / "POSCAR"
    ).is_symlink()
    if "POSCAR" in remote_input_sources and (explicit_local_poscar or local_poscar_exists):
        return (
            {"status": "blocked", "blockers": ["vasp_poscar_source_conflict"]},
            {"execution_order": []},
            None,
        )
    generated_remote_conflicts = set(remote_input_sources) & {"INCAR", "KPOINTS"}
    if input_bundle_arguments and generated_remote_conflicts:
        return (
            {
                "status": "blocked",
                "blockers": ["vasp_generated_input_source_conflict"],
                "conflicting_inputs": sorted(generated_remote_conflicts),
            },
            {"execution_order": []},
            None,
        )

    if backend != "local" and "POTCAR" in remote_input_sources:
        from project_vasp import stage_remote_inputs
        from servers.vasp_daily import daily_vasp_submit

        staged = stage_remote_inputs(
            {**arguments, "project_root": str(project_root)}, run_remote_process
        )
        info = {
            "remote_staging": staged,
            "readback_verified": staged.get("readback_verified", False),
        }
        if arguments.get("execute") is not True or not staged.get("readback_verified"):
            return staged, info, None
        checked = daily_vasp_submit(
            {**arguments, "workdir": arguments["remote_workdir"], "dry_run": True}
        )
        info["submission_preflight"] = checked
        return checked, info, None

    execute = arguments.get("execute") is True
    remote_workdir = optional_string(arguments.get("remote_workdir")) or optional_string(
        nested_preflight.get("remote_workdir")
    )
    if not remote_workdir and backend != "local":
        nested_workdir = optional_string(nested_preflight.get("workdir"))
        if nested_workdir and nested_workdir.startswith("/"):
            remote_workdir = nested_workdir
    explicit_local_potcar = optional_string(
        input_bundle_arguments.get("potcar_path")
    ) or optional_string(nested_preflight.get("potcar_path"))
    local_potcar = (
        Path(explicit_local_potcar) if explicit_local_potcar else local_bundle_path / "POTCAR"
    )
    remote_potcar_generation = (
        backend != "local"
        and "POTCAR" not in remote_input_sources
        and not explicit_local_potcar
        and not (local_potcar.is_file() and not local_potcar.is_symlink())
    )
    if remote_potcar_generation and execute and not remote_workdir:
        return (
            {"status": "blocked", "blockers": ["remote_workdir_required"]},
            {"execution_order": ["local_input_generation", "remote_potcar_generation"]},
            None,
        )
    if (
        remote_potcar_generation
        and execute
        and normalize_execution_mode(
            arguments.get("execution_mode"),
            default=active_execution_mode() or configured_execution_mode(),
        )
        is ExecutionMode.CONTROLLED
    ):
        return (
            {
                "status": "blocked",
                "blockers": ["controlled_remote_potcar_bundle_binding_unsupported"],
            },
            {"execution_order": ["local_input_generation", "remote_potcar_generation"]},
            None,
        )
    if backend != "local" and remote_input_sources and not remote_potcar_generation:
        from project_vasp import stage_remote_inputs
        from servers.vasp_daily import daily_vasp_submit

        staged = stage_remote_inputs(
            {**arguments, "project_root": str(project_root)}, run_remote_process
        )
        info = {
            "remote_staging": staged,
            "readback_verified": staged.get("readback_verified", False),
        }
        if arguments.get("execute") is not True or not staged.get("readback_verified"):
            return staged, info, None
        checked = daily_vasp_submit({**arguments, "workdir": remote_workdir, "dry_run": True})
        info["submission_preflight"] = checked
        return checked, info, None

    stage_info: JsonDict = {
        "execution_order": [
            "local_input_generation",
            "local_input_check" if not remote_potcar_generation else "remote_input_check_deferred",
            "remote_input_staging",
            "remote_readback_verification",
            *(["remote_potcar_generation"] if remote_potcar_generation else []),
            "submission_preflight",
        ],
        "local_bundle_dir": str(local_bundle_path),
        **(
            {
                "remote_potcar_source": "vaspkit_default",
                "local_potcar_materialized": False,
            }
            if remote_potcar_generation
            else {}
        ),
    }
    compile_result: JsonDict | None = None
    if input_bundle_arguments:
        compile_arguments = dict(input_bundle_arguments)
        compile_arguments["workdir"] = str(local_bundle_path)
        compile_arguments.setdefault(
            "task_family", optional_string(arguments.get("task_family")) or "default"
        )
        if remote_potcar_generation:
            compile_arguments["defer_potcar"] = True
        compile_arguments["write"] = execute
        compile_result = lifecycle_delegate_tool(
            server="vasp",
            tool="vasp_input_bundle_compile",
            arguments=compile_arguments,
        )
        stage_info["local_generation"] = _project_facade_result_payload(compile_result)
        if _project_facade_delegated_blocked(compile_result):
            return compile_result, stage_info, None
    generated_preview_without_files = (
        not execute
        and compile_result is not None
        and _project_facade_result_payload(compile_result).get("status") in {"preview", "planned"}
        and not all(
            (local_bundle_path / name).is_file() and not (local_bundle_path / name).is_symlink()
            for name in (
                ("INCAR", "KPOINTS", "POSCAR")
                if remote_potcar_generation
                else ("INCAR", "KPOINTS", "POSCAR", "POTCAR")
            )
        )
    )
    local_check = (
        {
            "call_status": "ok",
            "result": {
                "status": "deferred",
                "required_files": ["INCAR", "KPOINTS", "POSCAR"],
                "deferred_files": ["POTCAR"],
                "message": "POTCAR 将在远端由 VASPKIT 生成, 完整输入检查在远端完成。",
            },
        }
        if remote_potcar_generation
        else {
            "call_status": "ok",
            "result": {
                "status": "planned",
                "message": "输入尚未写入本地目录; 预览不执行本地文件检查。",
            },
        }
        if generated_preview_without_files
        else lifecycle_delegate_tool(
            server="vasp",
            tool="vasp_validate_input_set",
            arguments={"backend": "local", "workdir": str(local_bundle_path)},
        )
    )
    stage_info["local_check"] = _project_facade_result_payload(local_check)
    if _project_facade_delegated_blocked(local_check):
        return local_check, stage_info, None

    handoff = _project_facade_result_payload(compile_result or {}).get("submit_handoff")
    handoff = handoff if isinstance(handoff, dict) else {}
    if remote_potcar_generation:
        handoff = {}
    if backend != "local":
        if not remote_workdir:
            return (
                (
                    {
                        "status": "blocked",
                        "blockers": ["remote_workdir_required"],
                        "message": "远端准备需要明确提供远端任务目录。",
                    },
                    stage_info,
                    None,
                )
                if execute
                else (
                    {"status": "planned", "blockers": []},
                    {**stage_info, "remote_staging": {"status": "planned"}},
                    None,
                )
            )
        stage_info["remote_workdir"] = remote_workdir
        if execute:
            lease_block = _project_facade_remote_lease_block(
                arguments,
                project_root=project_root,
                engine="vasp",
                operation="prepare",
                remote_paths=[remote_workdir],
            )
            if lease_block is not None:
                return lease_block, stage_info, None
            if remote_potcar_generation:
                potcar_ticket = issue_project_operation_ticket(
                    {**arguments, "project_root": str(project_root)},
                    action="generate_potcar_default",
                    engine="vasp",
                    operation="prepare",
                    target=target,
                    remote_paths=[remote_workdir],
                    expected_artifacts=["POTCAR"],
                    command_candidates=[f"generate_potcar_default workdir={remote_workdir}"],
                )
                if potcar_ticket.get("status") != "authorized":
                    return (
                        {
                            "status": "blocked",
                            "blockers": list(
                                potcar_ticket.get("blockers") or ["project_lease_required"]
                            ),
                            "authorization": potcar_ticket,
                        },
                        stage_info,
                        None,
                    )
                from project_vasp import stage_remote_inputs

                staged = stage_remote_inputs(
                    {
                        **arguments,
                        "project_root": str(project_root),
                        "local_bundle_dir": str(local_bundle_path),
                        "remote_workdir": remote_workdir,
                        "generate_remote_potcar": True,
                    },
                    run_remote_process,
                )
                stage_info["remote_staging"] = staged
                if not staged.get("readback_verified"):
                    return (
                        {
                            "status": "blocked",
                            "blockers": list(
                                staged.get("blockers") or ["remote_input_staging_not_verified"]
                            ),
                            "remote_staging": staged,
                        },
                        stage_info,
                        None,
                    )
                potcar_arguments: JsonDict = {
                    "backend": "remote",
                    "target": target,
                    "workdir": remote_workdir,
                    "profile": "vaspkit_default",
                    "write": True,
                    "authorization_ticket_path": potcar_ticket["ticket_path"],
                    "timeout_seconds": int(arguments.get("timeout_seconds") or 600),
                }
                for source in (input_bundle_arguments, nested_preflight, arguments):
                    for key in ("potential_family", "potential_mapping"):
                        if source.get(key) is not None:
                            potcar_arguments.setdefault(key, source[key])
                generated = lifecycle_delegate_tool(
                    server="vasp",
                    tool="generate_potcar_default",
                    arguments=potcar_arguments,
                )
                generated_payload = _project_facade_result_payload(generated)
                stage_info["remote_potcar_generation"] = generated_payload
                if (
                    _project_facade_delegated_blocked(generated)
                    or generated_payload.get("status") != "written"
                ):
                    return generated, stage_info, None
                staged_identity = staged.get("input_identity")
                staged_identity = staged_identity if isinstance(staged_identity, dict) else {}
                output = generated_payload.get("output")
                output = output if isinstance(output, dict) else {}
                verification = generated_payload.get("verification")
                verification = verification if isinstance(verification, dict) else {}
                potcar_digest = str(output.get("sha256") or "")
                if potcar_digest.startswith("sha256:"):
                    potcar_digest = potcar_digest.removeprefix("sha256:")
                verified_potcar_digest = str(verification.get("potcar_sha256") or "")
                if verified_potcar_digest.startswith("sha256:"):
                    verified_potcar_digest = verified_potcar_digest.removeprefix("sha256:")
                potcar_size = output.get("byte_size")
                safe_input_identity = {
                    name: {"sha256": str(details.get("sha256") or ""), "source": "remote_stage"}
                    for name, details in staged_identity.items()
                    if name in {"INCAR", "POSCAR", "KPOINTS"}
                    and isinstance(details, dict)
                    and re.fullmatch(r"[a-fA-F0-9]{64}", str(details.get("sha256") or ""))
                }
                if (
                    isinstance(potcar_size, int)
                    and not isinstance(potcar_size, bool)
                    and potcar_size > 0
                    and re.fullmatch(r"[a-fA-F0-9]{64}", potcar_digest)
                    and potcar_digest.lower() == verified_potcar_digest.lower()
                ):
                    safe_input_identity["POTCAR"] = {
                        "sha256": potcar_digest.lower(),
                        "bytes": potcar_size,
                        "source": "remote_vaspkit_default",
                        "content_redacted": True,
                    }
                stage_info["input_identity"] = safe_input_identity
                stage_info["readback_verified"] = bool(
                    staged.get("readback_verified")
                    and {"INCAR", "POSCAR", "KPOINTS"} <= set(safe_input_identity)
                    and "POTCAR" in safe_input_identity
                    and verification.get("status") == "ok"
                )
                if not stage_info["readback_verified"]:
                    return (
                        {
                            "status": "blocked",
                            "blockers": ["remote_potcar_verification_not_confirmed"],
                            "remote_potcar_generation": generated_payload,
                        },
                        stage_info,
                        None,
                    )
            else:
                materialize_arguments = (
                    dict(arguments.get("materialize_arguments"))
                    if isinstance(arguments.get("materialize_arguments"), dict)
                    else {}
                )
                manifest_value = optional_string(
                    arguments.get("materialization_manifest_path")
                ) or optional_string(arguments.get("manifest_path"))
                if not manifest_value or manifest_value.startswith("/"):
                    manifest_value = str(
                        project_root / ".chem-compute" / "manifests" / f"{task_id}.json"
                    )
                manifest_path, manifest_error = _project_facade_resolve_local_path(
                    manifest_value, project_root=project_root, field="manifest_path"
                )
                if manifest_error is not None or manifest_path is None:
                    return (
                        manifest_error
                        or {
                            "status": "blocked",
                            "blockers": ["manifest_path_invalid"],
                        },
                        stage_info,
                        None,
                    )
                materialize_arguments.update(
                    {
                        "backend": backend,
                        "target": target,
                        "local_bundle_dir": str(local_bundle_path),
                        "remote_workdir": remote_workdir,
                        "manifest_path": str(manifest_path),
                        "project_root": str(project_root),
                    }
                )
                for key in (
                    "project_lease_path",
                    "lease_id",
                    "resources",
                    "timeout_seconds",
                ):
                    if arguments.get(key) is not None:
                        materialize_arguments[key] = arguments[key]
                for key in (
                    "input_bundle_ref",
                    "input_bundle_manifest_ref",
                    "input_bundle_gate_ref",
                    "input_bundle_gate_status",
                ):
                    if handoff.get(key) is not None:
                        materialize_arguments.setdefault(key, handoff[key])
                materialize_result = lifecycle_delegate_tool(
                    server="vasp",
                    tool="vasp_materialize_input_bundle",
                    arguments=materialize_arguments,
                )
                materialize_payload = _project_facade_result_payload(materialize_result)
                stage_info["remote_staging"] = materialize_payload
                stage_info["readback_verified"] = bool(materialize_payload.get("readback_verified"))
                if (
                    _project_facade_delegated_blocked(materialize_result)
                    or not stage_info["readback_verified"]
                ):
                    return materialize_result, stage_info, None
        else:
            stage_info["remote_staging"] = {"status": "planned"}
            stage_info["readback_verified"] = False
            if remote_potcar_generation and remote_workdir:
                potcar_arguments = {
                    "backend": "remote",
                    "target": target,
                    "workdir": remote_workdir,
                    "profile": "vaspkit_default",
                    "write": False,
                    "timeout_seconds": int(arguments.get("timeout_seconds") or 600),
                }
                for source in (input_bundle_arguments, nested_preflight, arguments):
                    for key in ("potential_family", "potential_mapping"):
                        if source.get(key) is not None:
                            potcar_arguments.setdefault(key, source[key])
                preview = lifecycle_delegate_tool(
                    server="vasp",
                    tool="generate_potcar_default",
                    arguments=potcar_arguments,
                )
                stage_info["remote_potcar_generation"] = _project_facade_result_payload(preview)
                if _project_facade_delegated_blocked(preview):
                    return preview, stage_info, None

    preflight_workdir = remote_workdir if backend != "local" else str(local_bundle_path)
    if (
        backend != "local"
        and normalize_execution_mode(
            arguments.get("execution_mode"),
            default=active_execution_mode() or configured_execution_mode(),
        )
        is not ExecutionMode.CONTROLLED
    ):
        if not execute:
            return (
                {"status": "planned", "blockers": [], "side_effects_executed": False},
                stage_info,
                None,
            )
        from servers.vasp_daily import daily_vasp_submit

        daily = daily_vasp_submit(
            {
                **nested_preflight,
                **arguments,
                "workdir": preflight_workdir,
                "project_root": str(project_root),
                "task_family": arguments.get("task_family"),
                "dry_run": True,
            }
        )
        return {"result": daily, "status": daily["status"]}, stage_info, None
    nested_preflight.update(
        {
            "workdir": preflight_workdir,
            "backend": backend,
            "target": target,
            "task_family": optional_string(arguments.get("task_family")) or "default",
            "logical_task_id": optional_string(arguments.get("logical_task_id")) or task_id,
            "campaign_root": arguments.get("campaign_root") or str(project_root),
        }
    )
    for key in (
        "input_bundle_ref",
        "input_bundle_manifest_ref",
        "input_bundle_gate_ref",
        "input_bundle_gate_status",
    ):
        if handoff.get(key) is not None:
            nested_preflight.setdefault(key, handoff[key])
    delegated_arguments: JsonDict = {
        "engine": "vasp",
        "workdir": preflight_workdir,
        "task_family": nested_preflight["task_family"],
        "backend": backend,
        "target": target,
        "execute": execute,
        "preflight_arguments": nested_preflight,
    }
    for key in (
        "logical_task_id",
        "campaign_root",
        "parameters",
        "resources",
        "task_id",
    ):
        if arguments.get(key) is not None:
            delegated_arguments[key] = arguments[key]
    return chem_compute_real_run_preflight(delegated_arguments), stage_info, None


def _project_facade_projection(
    *,
    action: str,
    project_root: Path,
    task_id: str,
    engine: str,
    workdir: Path,
    backend: str,
    delegated: JsonDict,
    execution_allowed: bool,
    execute_requested: bool | None = None,
    extra: JsonDict | None = None,
) -> JsonDict:
    """Expose a compact project result while keeping lifecycle internals private."""

    result = delegated.get("result")
    status_observation = delegated.get("scheduler_observation")
    job_context = result if isinstance(result, dict) else delegated
    result_status = result.get("status") if isinstance(result, dict) else None
    raw_status = (
        str(result_status or delegated.get("result_status") or delegated.get("status") or "unknown")
        .strip()
        .lower()
    )
    if raw_status in {"block", "blocked", "error", "failed", "denied", "missing"}:
        status = "blocked"
    elif raw_status in {"planned", "skip"}:
        status = "planned"
    elif raw_status in {"pass", "passed", "success", "completed"}:
        status = "ok"
    else:
        status = raw_status or "unknown"
    if action == "status" and isinstance(status_observation, dict):
        status = str(status_observation.get("status") or "unknown")
    blockers: list[str] = []
    for key in ("blockers", "status_evidence_blockers", "qualification_blockers"):
        values = delegated.get(key)
        if isinstance(values, list):
            blockers.extend(str(value) for value in values)
    target_error = delegated.get("target_error") or delegated.get("error")
    if isinstance(target_error, dict):
        blockers.append(str(target_error.get("code") or "target_tool_failed"))
    warnings: list[str] = []
    for key in ("warnings", "scientific_warnings"):
        values = delegated.get(key)
        if isinstance(values, list):
            warnings.extend(str(value) for value in values)
    if isinstance(result, dict):
        for key in ("blockers", "warnings", "scientific_warnings"):
            values = result.get(key)
            if isinstance(values, list):
                target = blockers if key == "blockers" else warnings
                target.extend(str(value) for value in values)
    scientific_blockers = {
        blocker.strip().lower()
        for blocker in blockers
        if blocker.strip().lower() in _PROJECT_SCIENTIFIC_WARNING_CODES
    }
    scientific_warnings = {
        warning.strip().lower()
        for warning in warnings
        if warning.strip().lower() in _PROJECT_SCIENTIFIC_WARNING_CODES
    }
    if scientific_blockers:
        scientific_warnings.update(scientific_blockers)
        blockers = [
            blocker for blocker in blockers if blocker.strip().lower() not in scientific_blockers
        ]
    if status == "blocked" and not blockers and scientific_warnings:
        status = "review"
    execution_performed = bool(
        delegated.get("execution_performed")
        or delegated.get("mutating_side_effects_executed")
        or delegated.get("side_effects_executed")
    )
    if isinstance(result, dict):
        execution_performed = execution_performed or bool(
            result.get("execution_performed")
            or result.get("mutating_side_effects_executed")
            or result.get("side_effects_executed")
            or result.get("submission_performed")
            or result.get("submission_attempted")
            or result.get("collection_performed")
            or result.get("analysis_performed")
        )
    remote_execution = result.get("remote_execution") if isinstance(result, dict) else None
    if isinstance(remote_execution, dict):
        execution_performed = execution_performed or remote_execution.get("status") == "completed"
    mode = active_execution_mode() or configured_execution_mode()
    extra_payload = dict(extra or {})
    job_id = job_context.get("job_id") or (
        job_context.get("scheduler_job_id") if action == "submit" else None
    )
    raw_job_ids = job_context.get("job_ids")
    job_ids = (
        [str(value) for value in raw_job_ids if isinstance(value, (str, int))]
        if isinstance(raw_job_ids, list)
        else []
    )
    if isinstance(job_id, (str, int)) and str(job_id) not in job_ids:
        job_ids.insert(0, str(job_id))
    if action == "collect" and execute_requested and isinstance(result, dict):
        from output_identity import collected_file_identity

        collection = extra_payload.get("gromacs_collection") or result
        if isinstance(collection, dict) and isinstance(collection.get("artifacts"), list):
            extra_payload.update(output_identity={}, output_origin="collected")
            try:
                extra_payload["output_identity"] = collected_file_identity(
                    collection, project_root=project_root
                )
            except (ValueError, OSError) as exc:
                code = (
                    str(exc)
                    if isinstance(exc, ValueError) and str(exc).startswith("output_")
                    else "output_collection_binding_failed"
                )
                blockers.append(code)
                status = "blocked"
    run_id = str(extra_payload.pop("run_id", "") or f"run.{mode.value}.{uuid.uuid4().hex[:16]}")
    return {
        "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
        "status": status,
        "action": action,
        "project_root": str(project_root),
        "task_id": task_id,
        "engine": engine,
        "backend": backend,
        "workdir": str(workdir),
        **({"job_id": str(job_id)} if isinstance(job_id, (str, int)) else {}),
        **({"job_ids": job_ids} if job_ids else {}),
        "execution_mode": mode.value,
        "run_id": run_id,
        "execution_allowed": bool(
            execution_allowed and status not in {"blocked", "invalid", "unknown"}
        ),
        "execute_requested": bool(
            execute_requested
            if execute_requested is not None
            else delegated.get("execute_requested") or delegated.get("execute")
        ),
        "execution_performed": execution_performed,
        "quality_status": "not_evaluated",
        "scientific_warnings": sorted(scientific_warnings),
        "evidence_level": "engineering_check" if status in {"ok", "planned"} else "none",
        "blockers": sorted(set(blockers)),
        "next_step": (
            "提交结果尚未确认, 先查询远端锁和队列, 不要重复提交。"
            if isinstance(result, dict)
            and result.get("submission_attempted")
            and not result.get("submission_performed")
            else "作业已提交, 使用返回的作业编号查看进度, 完成后收回结果。"
            if status == "submitted"
            else "结果文件已收回并核对哈希, 可以继续解析和检查计算质量。"
            if status == "collected"
            else "作业已确认失败或取消, 请查看失败说明并核对原始日志后安排下一步。"
            if action == "status" and status in {"failed", "cancelled"}
            else "调度器已确认作业完成, 可收回输出并检查收敛和科学适用性。"
            if action == "status" and status == "completed"
            else "作业仍在队列或运行中, 可继续查看进度与中间结果。"
            if action == "status" and status in {"running", "pending", "waiting"}
            else "作业状态尚未确认, 先核查队列与连接, 不重复提交。"
            if action == "status" and status == "unknown"
            else "已读取进度, 请根据返回的队列和日志观察判断作业状态。"
            if action == "status" and status == "ok"
            else "根据返回的观察和科学警告检查结果, 需要时调整下一步计算。"
            if action == "analyze" and status in {"ok", "review"}
            else "可继续查看检查结果; 这一步没有提交集群作业。"
            if status in {"ok", "planned"}
            else "先处理阻塞原因, 再重复当前项目入口。"
        ),
        "details": {
            **(
                {
                    "submission": {
                        key: result[key]
                        for key in (
                            "job_id",
                            "submission_attempted",
                            "submission_performed",
                            "input_identity",
                        )
                        if key in result
                    }
                }
                if action == "submit" and isinstance(result, dict)
                else {}
            ),
            "target_status": delegated.get("target_result_status"),
            "target_call_status": delegated.get("target_call_status"),
            "target_error": target_error,
            "status_evidence_complete": delegated.get(
                "status_evidence_complete",
                result.get("status_evidence_complete") if isinstance(result, dict) else None,
            ),
            "monitoring_evidence_status": delegated.get("monitoring_evidence_status"),
            **{
                key: delegated[key] if key in delegated else result[key]
                for key in (
                    "scheduler",
                    "scheduler_observation",
                    "progress",
                    "monitor_snapshot",
                    "failure_diagnosis",
                )
                if key in delegated or (isinstance(result, dict) and key in result)
            },
        },
        **(
            {"scheduler_terminal_confirmed": job_context["scheduler_terminal_confirmed"]}
            if "scheduler_terminal_confirmed" in job_context
            else {}
        ),
        "side_effects_executed": execution_performed,
        "mutating_side_effects_executed": bool(
            delegated.get("mutating_side_effects_executed")
            or (isinstance(result, dict) and result.get("submission_attempted"))
        ),
        "can_promote_to_success": False,
        **extra_payload,
    }


@project_authorization_call
def chem_compute_project_structure_screen(arguments: JsonDict) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    target_arguments = {
        key: value
        for key, value in arguments.items()
        if key not in {"decision_context", "execution_mode", "execution_binding"}
    }
    delegated_arguments: JsonDict = {
        "server": "vasp",
        "tool": "vasp_modeling_structure_screen_preview",
        "arguments": target_arguments,
        "execution_mode": mode.value,
    }
    for key in ("decision_context", "execution_binding"):
        if arguments.get(key) is not None:
            delegated_arguments[key] = arguments[key]
    result = chem_compute_call_tool(delegated_arguments)
    if result.get("call_status") != "ok":
        error = result.get("error")
        error = error if isinstance(error, dict) else {}
        return {
            "status": result.get("result_status") or "blocked",
            "blockers": [error.get("code") or "structure_screen_tool_call_failed"],
            "details": error.get("details") or {},
        }
    payload = result.get("result")
    return dict(payload) if isinstance(payload, dict) else {"status": "unknown"}


def chem_compute_project_prepare(arguments: JsonDict) -> JsonDict:
    """Prepare one project task through the existing engine preflight facade."""

    project_root, task_id, workdir, error = _project_facade_project_and_task(arguments)
    engine = normalize_engine_name(arguments.get("engine"))
    backend = optional_string(arguments.get("backend")) or "local"
    if error is not None or project_root is None or task_id is None or workdir is None:
        return {
            "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
            "action": "prepare",
            "engine": engine,
            **(error or {"status": "blocked", "blockers": ["project_context_invalid"]}),
            "execution_allowed": False,
            "execute_requested": arguments.get("execute") is True,
            "quality_status": "not_evaluated",
            "scientific_warnings": [],
            "evidence_level": "none",
            "can_promote_to_success": False,
        }
    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="preflight_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="prepare",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=True,
            execute_requested=arguments.get("execute") is True,
        )
    arguments = normalized_arguments
    if (
        engine == "gaussian"
        and backend != "local"
        and normalize_execution_mode(
            arguments.get("execution_mode"),
            default=active_execution_mode() or configured_execution_mode(),
        )
        is not ExecutionMode.CONTROLLED
    ):
        from servers.gaussian_daily import daily_gaussian_submit

        molecular = bool(arguments.get("structure_path") or arguments.get("input_bundle_arguments"))
        preparation = {}
        if molecular:
            from project_gaussian import prepare_molecular_input

            daily, preparation = prepare_molecular_input(arguments, run_remote_process)
        elif arguments.get("execute") is not True:
            daily = {"status": "planned", "blockers": [], "can_submit": False}
        else:
            daily = daily_gaussian_submit(
                {**arguments, "workdir": arguments.get("remote_workdir"), "dry_run": True}
            )
        return _project_facade_projection(
            action="prepare",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "result": daily,
                "side_effects_executed": bool(preparation.get("input_path")),
                "mutating_side_effects_executed": bool(preparation.get("input_path")),
            },
            execution_allowed=daily.get("can_submit") is True,
            execute_requested=arguments.get("execute") is True,
            extra={
                "details": {"preflight": daily, "preparation": preparation},
                "input_file": daily.get("input_file") or arguments.get("input_file"),
                "input_identity": daily.get("input_identity", {}),
                "visualization_structures": preparation.get("visualization_structures", []),
            },
        )
    if engine not in {"vasp", "gaussian"}:
        engine_result = _project_facade_engine_call(
            engine=engine,
            action="prepare",
            arguments=arguments,
        )
        return _project_facade_projection(
            action="prepare",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=engine_result,
            execution_allowed=True,
            execute_requested=arguments.get("execute") is True,
        )
    if engine == "vasp" and (
        arguments.get("input_bundle_arguments")
        or arguments.get("local_bundle_dir")
        or arguments.get("remote_workdir")
        or arguments.get("materialize_arguments")
    ):
        delegated, prepare_stages, prepare_error = _project_facade_vasp_prepare(
            arguments,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
            backend=backend,
            target=optional_string(arguments.get("target")),
        )
        if prepare_error is not None:
            delegated = prepare_error
        local_generation = prepare_stages.get("local_generation")
        local_generation = local_generation if isinstance(local_generation, dict) else {}
        local_publication = local_generation.get("publication")
        local_publication = local_publication if isinstance(local_publication, dict) else {}
        local_files_written = bool(local_publication.get("written_files"))
        remote_staging = prepare_stages.get("remote_staging")
        remote_staging = remote_staging if isinstance(remote_staging, dict) else {}
        staging_execution = remote_staging.get("execution")
        staging_execution = staging_execution if isinstance(staging_execution, dict) else {}
        remote_staging_attempted = (
            staging_execution.get("status") in {"completed", "failed"}
            and staging_execution.get("failure_class") != "launch_error"
        )
        remote_potcar_generation = prepare_stages.get("remote_potcar_generation")
        remote_potcar_generation = (
            remote_potcar_generation if isinstance(remote_potcar_generation, dict) else {}
        )
        remote_execution_performed = (
            remote_staging_attempted or remote_potcar_generation.get("execution_performed") is True
        )
        operation_performed = local_files_written or remote_execution_performed
        files_written = bool(
            local_files_written
            or remote_staging.get("status") == "prepared"
            or remote_potcar_generation.get("files_written") is True
        )
        input_identity = prepare_stages.get("input_identity")
        input_identity = input_identity if isinstance(input_identity, dict) else {}
        canonical_input_identity = {
            name: details["sha256"].lower()
            for name, details in sorted(input_identity.items())
            if isinstance(name, str)
            and isinstance(details, dict)
            and re.fullmatch(r"[a-fA-F0-9]{64}", str(details.get("sha256") or ""))
        }
        source_mode = (
            "preview"
            if arguments.get("execute") is not True
            else "real.remote"
            if remote_execution_performed
            else "real.local"
            if local_files_written
            else "mcp.handler"
        )
        return _project_facade_projection(
            action="prepare",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=delegated,
            execution_allowed=True,
            execute_requested=arguments.get("execute") is True,
            extra={
                "prepare_stages": prepare_stages,
                "source_mode": source_mode,
                "execution_performed": operation_performed,
                "files_written": files_written,
                "side_effects_executed": operation_performed,
                "mutating_side_effects_executed": operation_performed,
                **({"input_identity": input_identity} if input_identity else {}),
                **(
                    {
                        "input_hash": hashlib.sha256(
                            json.dumps(
                                canonical_input_identity,
                                sort_keys=True,
                                separators=(",", ":"),
                            ).encode("utf-8")
                        ).hexdigest()
                    }
                    if prepare_stages.get("readback_verified") is True and canonical_input_identity
                    else {}
                ),
            },
        )
    delegated_arguments: JsonDict = {
        "engine": engine,
        "project_root": str(project_root),
        "workdir": str(workdir),
        "task_family": optional_string(arguments.get("task_family")) or "default",
        "backend": backend,
        "target": optional_string(arguments.get("target")),
        "execute": bool(arguments.get("execute", False)),
    }
    if isinstance(arguments.get("preflight_arguments"), dict):
        delegated_arguments["preflight_arguments"] = dict(arguments["preflight_arguments"])
    for key in (
        "manifest_path",
        "structure_path",
        "logical_task_id",
        "campaign_root",
        "parameters",
        "resources",
        "task_id",
    ):
        if arguments.get(key) is not None:
            delegated_arguments[key] = arguments[key]
    delegated = chem_compute_real_run_preflight(delegated_arguments)
    return _project_facade_projection(
        action="prepare",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=delegated,
        execution_allowed=True,
        execute_requested=arguments.get("execute") is True,
        extra={"prepare_executed": bool(delegated.get("side_effects_executed"))},
    )


@project_authorization_call
@project_task_call
def chem_compute_project_status(arguments: JsonDict) -> JsonDict:
    """Read one project task's scheduler/progress state through the existing facade."""

    project_root, task_id, workdir, error = _project_facade_project_and_task(arguments)
    engine = normalize_engine_name(arguments.get("engine"))
    backend = optional_string(arguments.get("backend")) or "remote"
    if error is not None or project_root is None or task_id is None or workdir is None:
        return {
            "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
            "action": "status",
            "engine": engine,
            **(error or {"status": "blocked", "blockers": ["project_context_invalid"]}),
            "execution_allowed": False,
            "execute_requested": arguments.get("execute") is True,
            "quality_status": "not_evaluated",
            "scientific_warnings": [],
            "evidence_level": "none",
            "can_promote_to_success": False,
        }
    manifest_error = _project_facade_remote_ml_manifest_error(
        arguments,
        backend=backend,
        action="status",
    )
    if engine == "ml" and manifest_error is not None:
        return _project_facade_projection(
            action="status",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=manifest_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="status",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    arguments = normalized_arguments
    require_authenticated_source = arguments.get("require_authenticated_source", False)
    if type(require_authenticated_source) is not bool:
        return _project_facade_projection(
            action="status",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["authenticated_source_requirement_invalid"],
            },
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    if engine not in {"vasp", "gaussian"}:
        engine_result = _project_facade_engine_call(
            engine=engine,
            action="status",
            arguments=arguments,
        )
        return _project_facade_projection(
            action="status",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=engine_result,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    status_arguments: JsonDict = {
        "engine": engine,
        "target": optional_string(arguments.get("target")),
        "job_ids": [str(item) for item in arguments.get("job_ids") or []],
        "workdir": str(workdir),
        "workdirs": [remote_workdir] if remote_workdir else [],
        "remote_workdir": remote_workdir,
        "remote_root": optional_string(arguments.get("remote_root")),
        "input_file": arguments.get("input_file"),
        "timeout_seconds": arguments.get("timeout_seconds"),
        "backend": backend,
        "include_scheduler": arguments.get("include_scheduler", True),
        "include_progress": arguments.get("include_progress", True),
        "execute": bool(arguments.get("execute", False)),
    }
    if arguments.get("manifest_path") is not None:
        status_arguments["manifest_path"] = arguments["manifest_path"]
    delegated = chem_compute_real_run_status(status_arguments)
    projected = _project_facade_projection(
        action="status",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=delegated,
        execution_allowed=False,
        execute_requested=arguments.get("execute") is True,
        extra={"status_executed": bool(arguments.get("execute", False))},
    )
    return _project_facade_observe_running(
        arguments,
        projected,
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
    )


def _project_facade_observe_running(
    arguments: JsonDict,
    result: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    engine: str,
    workdir: Path,
    backend: str,
) -> JsonDict:
    """A best-effort read is part of observation, never a terminal DAG event."""
    mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    if (
        arguments.get("execute") is not True
        or arguments.get("dry_run") is True
        or arguments.get("include_progress") is False
        or arguments.get("include_intermediate") is False
        or mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}
        or result.get("status") != "running"
        or len(arguments.get("job_ids") or []) != 1
        or backend == "local"
    ):
        return result
    output = dict(result)
    output.update(
        intermediate_observation_status="unavailable",
        output_identity={},
        output_origin=None,
        parser_contract=None,
    )
    if arguments.get("require_authenticated_source") is True:
        output.update(
            intermediate_observation_status="blocked",
            intermediate_observation_blockers=[
                "authenticated_source_required_for_project_observation"
            ],
            source_issuance_authenticated=False,
        )
        return output
    warning = "计算运行中: 能量和结构仅为临时观察, 不代表最终收敛或自由能结果"
    output["warnings"] = [
        *result.get("warnings", []),
        "计算仍在运行, 本次未取得稳定的中途输出; 如有此前观察则继续保留, 稍后重查。",
    ]
    options = {
        **arguments,
        "timeout_seconds": min(int(arguments.get("timeout_seconds") or 15), 15),
        "_observation_max_bytes": 8_000_000,
        "analysis_kind": "output",
        "parser": "text_summary",
        "max_bytes": 8_000_000,
        "local_dir": str(
            project_root / ".chem-compute" / "observations" / task_id / uuid.uuid4().hex
        ),
    }
    # A status request cannot smuggle a separate analysis destination or path.
    options.pop("analyze_arguments", None)
    try:
        if engine == "vasp":
            names = []
            for name in ("OUTCAR", "OSZICAR", "CONTCAR"):
                probe = resolve_remote_transfer_source(
                    optional_string(arguments.get("target")),
                    posixpath.join(str(arguments.get("remote_workdir") or ""), name),
                    timeout_seconds=options["timeout_seconds"],
                    max_file_bytes=options["_observation_max_bytes"],
                )
                if probe.get("status") == "completed" and probe.get("path"):
                    names.append(name)
            if not names:
                output["intermediate_observation_blockers"] = ["intermediate_outputs_unavailable"]
                return output
            options["artifact_names"] = names
            analyze = _project_facade_vasp_analyze
        else:
            options["gaussian_log_name"] = (
                Path(str(arguments.get("input_file") or "input.gjf")).stem + ".log"
            )
            analyze = _project_facade_gaussian_analyze
        observation = analyze(
            options,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
            backend=backend,
            execute_requested=True,
        )
    except Exception as exc:
        output["intermediate_observation_blockers"] = [
            "intermediate_read_failed:" + type(exc).__name__
        ]
        return output
    if (
        _project_facade_delegated_blocked(observation)
        or not observation.get("output_identity")
        or not observation.get("parser_contract")
    ):
        output["intermediate_observation_blockers"] = observation.get("blockers") or [
            "intermediate_output_not_bound"
        ]
        return output
    for key in (
        "analysis_result",
        "output_identity",
        "output_origin",
        "parser_contract",
        "visualization_structures",
        "structure_preview_unavailable",
    ):
        if key in observation:
            output[key] = observation[key]
    output["parser_parameters"] = {
        **observation.get("parser_parameters", {}),
        "intermediate_observation": True,
    }
    output["warnings"] = [*result.get("warnings", []), warning]
    output.update(intermediate_observation=True, intermediate_observation_status="observed")
    return output


def _project_facade_daily_submit(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    engine: str,
    workdir: Path,
    backend: str,
) -> JsonDict:
    from servers.gaussian_daily import daily_gaussian_submit
    from servers.vasp_daily import daily_vasp_submit

    submit = daily_vasp_submit if engine == "vasp" else daily_gaussian_submit
    action = "submit_canonical_vasp_task" if engine == "vasp" else "submit_canonical_slurm"
    artifacts = (
        ["OUTCAR", "OSZICAR", "vasprun.xml", "CONTCAR"]
        if engine == "vasp"
        else [Path(str(arguments.get("input_file") or "input.gjf")).stem + ".log"]
    )
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    if not remote_workdir:
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={"status": "BLOCK", "blockers": ["remote_workdir_required"]},
            execution_allowed=False,
        )
    daily_arguments = {
        **arguments,
        "workdir": remote_workdir,
        "dry_run": arguments.get("execute") is not True,
    }
    ticket: JsonDict | None = None
    run_id = "daily." + uuid.uuid4().hex
    record_args: JsonDict = {}
    if arguments.get("execute") is True:
        ticket = issue_project_operation_ticket(
            arguments,
            action=action,
            engine=engine,
            operation="submit",
            target=optional_string(arguments.get("target")),
            remote_paths=[remote_workdir],
            expected_artifacts=artifacts,
        )
        if ticket.get("status") != "authorized":
            return _project_facade_projection(
                action="submit",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated=ticket,
                execution_allowed=False,
            )
        daily_arguments["authorization_ticket_path"] = ticket["ticket_path"]
        daily_arguments.setdefault("remote_root", ticket.get("remote_root"))
        record_args = {
            "ticket_path": ticket["ticket_path"],
            "target": arguments.get("target"),
            "run_id": run_id,
            "command": action,
            "outcome_summary": f"{runtime_server_version()} task={task_id} workdir={remote_workdir}",
        }
        started = authorization_record_execution({**record_args, "status": "started"})
        if started.get("status") != "ok":
            return _project_facade_projection(
                action="submit",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated=started,
                execution_allowed=False,
            )
    try:
        result = submit(daily_arguments)
    except Exception as exc:
        result = {
            "status": "BLOCK",
            "blockers": ["daily_execution_error_check_remote_before_retry"],
            "submission_attempted": ticket is not None,
            "submission_performed": False,
            "exception_type": type(exc).__name__,
            "retry_permitted": False,
        }
    if ticket is not None:
        try:
            result["execution_record"] = authorization_record_execution(
                {**record_args, "status": result["status"], "job_id": result.get("job_id")}
            )
            if result["execution_record"].get("status") != "ok":
                result["recording_error"] = "execution_record_not_saved"
                result["retry_permitted"] = False
        except Exception as exc:
            result["recording_error"] = type(exc).__name__
            result["retry_permitted"] = False
    return _project_facade_projection(
        action="submit",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated={"result": result, "status": result["status"]},
        execution_allowed=result.get("can_submit") is True,
        execute_requested=arguments.get("execute") is True,
        extra={
            "submit_executed": result.get("submission_performed") is True,
            "job_id": result.get("job_id"),
            "run_id": run_id,
            "details": {"submission": result},
        },
    )


@project_authorization_call
@project_task_call
def chem_compute_project_submit(arguments: JsonDict) -> JsonDict:
    """Submit a project task without exposing internal ticket/binding fields."""

    project_root, task_id, workdir, error = _project_facade_project_and_task(arguments)
    engine = normalize_engine_name(arguments.get("engine"))
    backend = optional_string(arguments.get("backend")) or "remote"
    if error is not None or project_root is None or task_id is None or workdir is None:
        return {
            "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
            "action": "submit",
            "engine": engine,
            **(error or {"status": "blocked", "blockers": ["project_context_invalid"]}),
            "execution_allowed": False,
            "execute_requested": arguments.get("execute") is True,
            "quality_status": "not_evaluated",
            "scientific_warnings": [],
            "evidence_level": "none",
            "can_promote_to_success": False,
        }
    manifest_error = _project_facade_remote_ml_manifest_error(
        arguments,
        backend=backend,
        action="submit",
    )
    if engine == "ml" and manifest_error is not None:
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=manifest_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="submit_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    arguments = normalized_arguments
    execution_mode = active_execution_mode() or normalize_execution_mode(
        arguments.get("execution_mode"),
        default=configured_execution_mode(),
    )
    daily_bounded_md_submit = (
        engine == "md"
        and backend != "local"
        and execution_mode in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}
        and arguments.get("execute") is True
    )
    if (
        engine in {"vasp", "gaussian"}
        and backend != "local"
        and execution_mode is not ExecutionMode.CONTROLLED
    ):
        with project_authorization_scope(str(project_root)):
            return _project_facade_daily_submit(
                arguments,
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
            )
    if engine in {"vasp", "gaussian"} and backend == "local" and arguments.get("execute") is True:
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "BLOCK",
                "blockers": ["local_engine_execution_not_implemented"],
                "message": "本机执行尚未接通, 请使用配置好的远端计算环境。",
            },
            execution_allowed=False,
            execute_requested=True,
        )
    nested_submit = arguments.get("submit_arguments")
    nested_submit = nested_submit if isinstance(nested_submit, dict) else {}
    submit_remote_paths: list[str] = []
    submit_path_fields = ("remote_workdir", "submission_locator")
    if engine not in {"ml", "md"}:
        submit_path_fields = (*submit_path_fields, "workdir")
    for key in submit_path_fields:
        value = nested_submit.get(key) or arguments.get(key)
        if optional_string(value):
            submit_remote_paths.append(str(value))
    if engine == "ml" and optional_string(arguments.get("manifest_path")):
        submit_remote_paths.append(str(arguments["manifest_path"]))
    lease_block = None
    if not daily_bounded_md_submit:
        lease_block = _project_facade_remote_lease_block(
            arguments,
            project_root=project_root,
            engine=engine,
            operation="submit",
            remote_paths=submit_remote_paths,
        )
    if lease_block is not None:
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=lease_block,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    internal_authorization: JsonDict | None = None
    if (
        engine in {"ml", "md"}
        and backend != "local"
        and arguments.get("execute") is True
        and not daily_bounded_md_submit
        and not optional_string(arguments.get("authorization_ticket_path"))
    ):
        md_artifacts = [str(item) for item in arguments.get("artifact_names") or []]
        internal_authorization = issue_project_operation_ticket(
            arguments,
            action="md_engine_gromacs_run" if engine == "md" else "mlip_submit_batch",
            engine=engine,
            operation="submit",
            target=optional_string(arguments.get("target")),
            remote_paths=(
                [
                    str(value)
                    for value in (
                        arguments.get("remote_workdir"),
                        (
                            posixpath.join(
                                str(arguments.get("remote_workdir") or ""),
                                str(arguments.get("tpr_path")),
                            )
                            if engine == "md" and arguments.get("tpr_path")
                            else arguments.get("tpr_path")
                        ),
                        arguments.get("manifest_path"),
                    )
                    if optional_string(value)
                ]
            ),
            expected_artifacts=md_artifacts,
            command_candidates=[
                "md_engine_gromacs_run" if engine == "md" else "mlip_submit_batch",
                "sbatch" if engine == "md" else "",
            ],
        )
        if internal_authorization.get("status") != "authorized":
            return _project_facade_projection(
                action="submit",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated={
                    "status": "blocked",
                    "blockers": list(
                        internal_authorization.get("blockers") or ["project_lease_required"]
                    ),
                    "authorization": internal_authorization,
                },
                execution_allowed=False,
                extra={"internal_authorization": internal_authorization},
            )
        arguments["authorization_ticket_path"] = internal_authorization["ticket_path"]
    if engine not in {"vasp", "gaussian"}:
        engine_result = _project_facade_engine_call(
            engine=engine,
            action="submit",
            arguments=arguments,
        )
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=engine_result,
            execution_allowed=lease_block is None,
            execute_requested=arguments.get("execute") is True,
            extra=(
                {"internal_authorization": internal_authorization}
                if internal_authorization
                else None
            ),
        )
    submit_arguments: JsonDict = {
        "engine": engine,
        "project_root": str(project_root),
        "request_id": optional_string(arguments.get("request_id")) or f"project.{task_id}",
        "submission_locator": optional_string(arguments.get("submission_locator")) or str(workdir),
        "submission_ref": {
            "ref_id": "sha256:" + hashlib.sha256(str(workdir).encode("utf-8")).hexdigest(),
            "ref_type": f"{engine}_submission_request",
        },
        "workdir": str(workdir),
        "task_family": optional_string(arguments.get("task_family")) or "default",
        "backend": backend,
        "target": optional_string(arguments.get("target")),
        "execute": bool(arguments.get("execute", False)),
    }
    for key in ("project_lease_path", "lease_id"):
        if arguments.get(key) is not None:
            submit_arguments[key] = arguments[key]
    if arguments.get("manifest_path") is not None:
        submit_arguments["manifest_path"] = arguments["manifest_path"]
    for key in ("parameters", "resources", "task_id", "logical_task_id"):
        if arguments.get(key) is not None:
            submit_arguments[key] = arguments[key]
    nested = arguments.get("submit_arguments")
    if isinstance(nested, dict):
        submit_arguments["submit_arguments"] = dict(nested)
    delegated = chem_compute_real_run_submit(submit_arguments)
    return _project_facade_projection(
        action="submit",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=delegated,
        execution_allowed=lease_block is None,
        execute_requested=arguments.get("execute") is True,
        extra={"submit_executed": bool(delegated.get("side_effects_executed"))},
    )


@project_authorization_call
@project_task_call
def chem_compute_project_collect(arguments: JsonDict) -> JsonDict:
    """Collect project artifacts while keeping transfer details behind the facade."""

    project_root, task_id, workdir, error = _project_facade_project_and_task(arguments)
    engine = normalize_engine_name(arguments.get("engine"))
    backend = optional_string(arguments.get("backend")) or "remote"
    if error is not None or project_root is None or task_id is None or workdir is None:
        return {
            "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
            "action": "collect",
            "engine": engine,
            **(error or {"status": "blocked", "blockers": ["project_context_invalid"]}),
            "execution_allowed": False,
            "execute_requested": arguments.get("execute") is True,
            "quality_status": "not_evaluated",
            "scientific_warnings": [],
            "evidence_level": "none",
            "can_promote_to_success": False,
        }
    manifest_error = _project_facade_remote_ml_manifest_error(
        arguments,
        backend=backend,
        action="collect",
    )
    if engine == "ml" and manifest_error is not None:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=manifest_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="collect_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    arguments = normalized_arguments
    require_authenticated_source = arguments.get("require_authenticated_source", False)
    if type(require_authenticated_source) is not bool:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["authenticated_source_requirement_invalid"],
            },
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    source_attestations = [
        value
        for value in (
            arguments.get("source_attestation"),
            *_nested_collection_source_attestations(arguments.get("collect_arguments")),
        )
        if value is not None
    ]
    if source_attestations and any(
        value != source_attestations[0] for value in source_attestations[1:]
    ):
        source_attestation_error = {
            "status": "BLOCK",
            "blockers": ["source_attestation_conflict"],
            "source_issuance_authenticated": False,
        }
    else:
        source_attestation = source_attestations[0] if source_attestations else None
        _, source_attestation_error = _validate_remote_collection_source_attestation_argument(
            source_attestation
        )
    if source_attestation_error is not None:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=source_attestation_error,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    collector = optional_string(arguments.get("collector"))
    submission_output = arguments.get("submission_output")
    if collector is not None or submission_output is not None:
        if (
            collector != "vasp_submission"
            or engine != "vasp"
            or submission_output is None
            or backend == "local"
            or source_attestation is not None
        ):
            return _project_facade_projection(
                action="collect",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated={
                    "status": "blocked",
                    "blockers": ["original_vasp_submission_collection_request_invalid"],
                },
                execution_allowed=False,
                execute_requested=arguments.get("execute") is True,
            )
        trusted_target: str | None = None
        trusted_remote_workdir: str | None = None
        if arguments.get("execute") is True and arguments.get("dry_run") is not True:
            try:
                trusted_target, trusted_remote_workdir = (
                    _project_facade_preflight_vasp_submission_collection(
                        submission_output,
                        project_root=project_root,
                        task_id=task_id,
                        workdir=workdir,
                        requested_target=optional_string(arguments.get("target")),
                        requested_remote_workdir=optional_string(arguments.get("remote_workdir")),
                        project_task_record=latest_task(arguments),
                    )
                )
            except (TypeError, ValueError, OSError, RuntimeError):
                return _project_facade_projection(
                    action="collect",
                    project_root=project_root,
                    task_id=task_id,
                    engine=engine,
                    workdir=workdir,
                    backend=backend,
                    delegated={
                        "status": "blocked",
                        "blockers": ["original_vasp_submission_project_binding_invalid"],
                        "source_issuance_authenticated": False,
                    },
                    execution_allowed=False,
                    execute_requested=True,
                    extra={
                        "collection_origin": "original_signed_submission",
                        "source_issuance_authenticated": False,
                        "details": {
                            "collection": {
                                "collection_origin": "original_signed_submission",
                                "source_issuance_authenticated": False,
                            }
                        },
                    },
                )
            lease_arguments = {**arguments, "target": trusted_target}
            lease_block = _project_facade_remote_lease_block(
                lease_arguments,
                project_root=project_root,
                engine="vasp",
                operation="collect",
                remote_paths=[trusted_remote_workdir],
            )
            if lease_block is not None:
                return _project_facade_projection(
                    action="collect",
                    project_root=project_root,
                    task_id=task_id,
                    engine=engine,
                    workdir=workdir,
                    backend=backend,
                    delegated=lease_block,
                    execution_allowed=False,
                    execute_requested=True,
                    extra={
                        "collection_origin": "original_signed_submission",
                        "source_issuance_authenticated": False,
                        "details": {
                            "collection": {
                                "collection_origin": "original_signed_submission",
                                "source_issuance_authenticated": False,
                            }
                        },
                    },
                )
        delegated = chem_compute_real_run_collect(
            {
                "engine": "vasp",
                "collector": "vasp_submission",
                "submission_output": submission_output,
                "execute": arguments.get("execute") is True,
                "dry_run": _project_facade_dry_run(arguments),
                "require_authenticated_source": True,
            }
        )
        nested_result = delegated.get("result")
        payload = nested_result if isinstance(nested_result, dict) else delegated
        source_authenticated = payload.get("source_issuance_authenticated") is True
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=delegated,
            execution_allowed=not _project_facade_delegated_blocked(delegated),
            execute_requested=arguments.get("execute") is True,
            extra={
                "collect_executed": bool(
                    payload.get("collection_write_confirmed")
                    or payload.get("remote_artifact_transfer_executed")
                ),
                "side_effects_executed": bool(
                    payload.get("remote_read_attempted")
                    or payload.get("collection_write_confirmed")
                ),
                "mutating_side_effects_executed": bool(payload.get("collection_write_confirmed")),
                "collection_origin": payload.get("collection_origin"),
                "source_issuance_authenticated": source_authenticated,
                "details": {"collection": payload},
            },
        )
    if source_attestation is not None:
        collection_origin = "local_import" if backend == "local" else "generic_remote_transfer"
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["source_attestation_verifier_unavailable"],
                "collection_origin": collection_origin,
                "source_issuance_authenticated": False,
            },
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
            extra={
                "details": {
                    "collection": {
                        "collection_origin": collection_origin,
                        "source_issuance_authenticated": False,
                    }
                }
            },
        )
    if require_authenticated_source:
        collection_origin = "local_import" if backend == "local" else "generic_remote_transfer"
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["authenticated_source_required_for_project_collection"],
                "collection_origin": collection_origin,
                "source_issuance_authenticated": False,
            },
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
            extra={
                "details": {
                    "collection": {
                        "collection_origin": collection_origin,
                        "source_issuance_authenticated": False,
                    }
                }
            },
        )
    internal_authorization: JsonDict | None = None
    execution_mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    read_only_remote_collection = execution_mode in {
        ExecutionMode.ASSIST,
        ExecutionMode.REPRODUCIBLE,
    }
    if engine not in {"vasp", "gaussian"}:
        lease_block = None
        if (
            engine in {"ml", "md"}
            and backend != "local"
            and arguments.get("execute") is True
            and arguments.get("dry_run") is not True
            and not (engine == "md" and read_only_remote_collection)
        ):
            manifest_path = optional_string(arguments.get("manifest_path"))
            remote_paths = [manifest_path] if manifest_path else []
            if engine == "md":
                md_remote_workdir = optional_string(arguments.get("remote_workdir"))
                md_tpr_path = optional_string(arguments.get("tpr_path"))
                if md_remote_workdir and md_tpr_path and not md_tpr_path.startswith("/"):
                    md_tpr_path = posixpath.join(md_remote_workdir, md_tpr_path)
                remote_paths.extend(
                    path
                    for path in (
                        md_remote_workdir,
                        md_tpr_path,
                    )
                    if path
                )
            lease_block = _project_facade_remote_lease_block(
                arguments,
                project_root=project_root,
                engine=engine,
                operation="collect",
                remote_paths=remote_paths,
            )
            if lease_block is not None:
                return _project_facade_projection(
                    action="collect",
                    project_root=project_root,
                    task_id=task_id,
                    engine=engine,
                    workdir=workdir,
                    backend=backend,
                    delegated=lease_block,
                    execution_allowed=False,
                    execute_requested=arguments.get("execute") is True,
                )
            if not optional_string(arguments.get("authorization_ticket_path")):
                internal_authorization = issue_project_operation_ticket(
                    arguments,
                    action=(
                        "md_engine_gromacs_run" if engine == "md" else "mlip_collect_batch_results"
                    ),
                    engine=engine,
                    operation="collect",
                    target=optional_string(arguments.get("target")),
                    remote_paths=remote_paths,
                    expected_artifacts=[
                        str(item) for item in arguments.get("artifact_names") or []
                    ],
                    command_candidates=[
                        "md_engine_gromacs_run" if engine == "md" else "mlip_collect_batch_results",
                    ],
                )
                if internal_authorization.get("status") != "authorized":
                    return _project_facade_projection(
                        action="collect",
                        project_root=project_root,
                        task_id=task_id,
                        engine=engine,
                        workdir=workdir,
                        backend=backend,
                        delegated={
                            "status": "blocked",
                            "blockers": list(
                                internal_authorization.get("blockers") or ["project_lease_required"]
                            ),
                            "authorization": internal_authorization,
                        },
                        execution_allowed=False,
                        execute_requested=arguments.get("execute") is True,
                        extra={"internal_authorization": internal_authorization},
                    )
                arguments["authorization_ticket_path"] = internal_authorization["ticket_path"]
        md_local_dir: Path | None = None
        md_remote_workdir = optional_string(arguments.get("remote_workdir"))
        if engine == "md":
            if backend != "local" and not md_remote_workdir and arguments.get("execute") is True:
                return _project_facade_projection(
                    action="collect",
                    project_root=project_root,
                    task_id=task_id,
                    engine=engine,
                    workdir=workdir,
                    backend=backend,
                    delegated={
                        "status": "blocked",
                        "blockers": ["remote_workdir_required"],
                    },
                    execution_allowed=False,
                    execute_requested=arguments.get("execute") is True,
                )
            local_dir_value = optional_string(arguments.get("local_dir")) or str(
                project_root / ".chem-compute" / "collected" / task_id
            )
            md_local_dir, local_dir_error = _project_facade_resolve_local_path(
                local_dir_value,
                project_root=project_root,
                field="local_dir",
            )
            if local_dir_error is not None or md_local_dir is None:
                return _project_facade_projection(
                    action="collect",
                    project_root=project_root,
                    task_id=task_id,
                    engine=engine,
                    workdir=workdir,
                    backend=backend,
                    delegated=local_dir_error
                    or {"status": "blocked", "blockers": ["local_dir_invalid"]},
                    execution_allowed=False,
                    execute_requested=arguments.get("execute") is True,
                )
        engine_result = _project_facade_engine_call(
            engine=engine,
            action="collect",
            arguments=arguments,
        )
        extra: JsonDict = {}
        if (
            engine == "md"
            and backend != "local"
            and arguments.get("execute") is True
            and arguments.get("dry_run") is not True
            and md_local_dir is not None
        ):
            engine_result, collection, analysis_handoff = _project_facade_collect_gromacs_artifacts(
                engine_result,
                arguments=arguments,
                project_root=project_root,
                local_dir=md_local_dir,
                remote_workdir=str(md_remote_workdir or ""),
            )
            extra.update(
                {
                    "gromacs_collection": collection,
                    "analysis_handoff": analysis_handoff,
                    "collect_executed": bool(engine_result.get("side_effects_executed")),
                }
            )
        if internal_authorization:
            extra["internal_authorization"] = internal_authorization
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=engine_result,
            execution_allowed=lease_block is None,
            execute_requested=arguments.get("execute") is True,
            extra=extra or None,
        )
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    if backend != "local" and not remote_workdir:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["remote_workdir_required"],
                "message": "远端收集必须明确提供远端工作目录, 不能回退到本机任务目录。",
            },
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    remote_workdir = remote_workdir or str(workdir)
    local_dir_value = optional_string(arguments.get("local_dir")) or str(
        project_root / ".chem-compute" / "collected" / task_id
    )
    local_dir = Path(local_dir_value).expanduser()
    if not local_dir.is_absolute():
        local_dir = project_root / local_dir
    local_dir = local_dir.resolve(strict=False)
    if not local_dir.is_relative_to(project_root):
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": ["local_dir_outside_project"]},
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    if backend != "local" and read_only_remote_collection:
        names = [str(name) for name in arguments.get("artifact_names") or []]
        names_precheck_blocked = False
        if arguments.get("execute") is not True or arguments.get("dry_run") is True:
            delegated = {"status": "planned", "blockers": []}
        elif not names or any(
            invalid_remote_artifact_pattern(name)
            or PurePosixPath(name).name != name
            or is_remote_sensitive_content_name(name)
            or (engine == "gaussian" and Path(name).suffix.lower() not in {".log", ".out"})
            for name in names
        ):
            delegated = {"status": "blocked", "blockers": ["explicit_safe_artifact_names_required"]}
            names_precheck_blocked = True
        else:
            delegated = _project_facade_collect_vasp_read_only_outputs(
                arguments=arguments,
                project_root=project_root,
                local_dir=local_dir,
                remote_workdir=remote_workdir,
                expected_artifacts=names,
            )
        payload = _project_facade_result_payload(delegated)
        retained_collection: JsonDict = {}
        if (
            engine == "vasp"
            and not names_precheck_blocked
            and arguments.get("execute") is True
            and arguments.get("dry_run") is not True
        ):
            # Nothing was read when the name precheck failed; don't add
            # "outputs missing" noise on top of the real blocker.
            retained_collection, collection_blockers = _project_facade_collect_vasp_outputs(
                delegated,
                project_root=project_root,
                local_dir=local_dir,
                remote_workdir=remote_workdir,
                expected_artifacts=names,
                target=optional_string(arguments.get("target")),
                create_observation=True,
            )
            if collection_blockers:
                payload = {
                    **payload,
                    "status": "blocked",
                    "blockers": sorted(
                        set([*(payload.get("blockers") or []), *collection_blockers])
                    ),
                }
                delegated = {
                    **delegated,
                    "status": "blocked",
                    "result": payload,
                }
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=delegated,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
            extra={
                "collect_executed": bool(
                    delegated.get("side_effects_executed") or payload.get("status") == "collected"
                ),
                "details": {"collection": payload},
                **({"vasp_collection": retained_collection} if retained_collection else {}),
            },
        )
    lease_block = _project_facade_remote_lease_block(
        arguments,
        project_root=project_root,
        engine=engine,
        operation="collect",
        remote_paths=[remote_workdir],
    )
    if lease_block is not None:
        return _project_facade_projection(
            action="collect",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=lease_block,
            execution_allowed=False,
            execute_requested=arguments.get("execute") is True,
        )
    collect_arguments: JsonDict = {
        "engine": engine,
        "project_root": str(project_root),
        "target": optional_string(arguments.get("target")),
        "backend": backend,
        "remote_workdir": remote_workdir,
        "local_dir": str(local_dir),
        "artifact_names": [str(item) for item in arguments.get("artifact_names") or []],
        "dry_run": _project_facade_dry_run(arguments),
        "execute": bool(arguments.get("execute", False)),
    }
    for key in ("project_lease_path", "lease_id"):
        if arguments.get(key) is not None:
            collect_arguments[key] = arguments[key]
    if arguments.get("manifest_path") is not None:
        collect_arguments["manifest_path"] = arguments["manifest_path"]
    for key in ("parameters", "resources", "task_id", "logical_task_id"):
        if arguments.get(key) is not None:
            collect_arguments[key] = arguments[key]
    nested_collect = arguments.get("collect_arguments")
    if isinstance(nested_collect, dict):
        collect_arguments["collect_arguments"] = dict(nested_collect)
    delegated = chem_compute_real_run_collect(collect_arguments)
    return _project_facade_projection(
        action="collect",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=delegated,
        execution_allowed=lease_block is None,
        execute_requested=arguments.get("execute") is True,
        extra={"collect_executed": bool(delegated.get("side_effects_executed"))},
    )


def _infer_analyze_backend(arguments: JsonDict, engine: str | None) -> str:
    """Default to local analysis when the caller points at existing local output.

    Without this, "analyze my existing VASP/Gaussian output" silently fell back
    to the remote backend and blocked on ``remote_workdir_required``.
    An explicit ``backend`` or any ``remote_workdir`` keeps the remote default.
    """

    if optional_string(arguments.get("remote_workdir")):
        return "remote"
    if engine == "vasp":
        output_dir = optional_string(arguments.get("vasp_output_dir"))
        if output_dir and Path(output_dir).expanduser().is_dir():
            return "local"
    if engine == "gaussian":
        log_path = optional_string(arguments.get("log_path"))
        if log_path and Path(log_path).expanduser().is_file():
            return "local"
    return "remote"


@project_authorization_call
@project_task_call
def chem_compute_project_analyze(arguments: JsonDict) -> JsonDict:
    """Analyze MD/Gaussian/VASP results, locally or from the project cluster."""

    project_root, task_id, workdir, error = _project_facade_project_and_task(arguments)
    engine = normalize_engine_name(arguments.get("engine"))
    backend = optional_string(arguments.get("backend")) or _infer_analyze_backend(arguments, engine)
    execute_requested = arguments.get("execute") is True
    if error is not None or project_root is None or task_id is None or workdir is None:
        return {
            "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
            "action": "analyze",
            "engine": engine,
            **(error or {"status": "blocked", "blockers": ["project_context_invalid"]}),
            "execution_allowed": False,
            "execute_requested": execute_requested,
            "quality_status": "not_evaluated",
            "scientific_warnings": [],
            "evidence_level": "none",
            "can_promote_to_success": False,
        }
    require_authenticated_source = arguments.get("require_authenticated_source", False)
    if type(require_authenticated_source) is not bool:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["authenticated_source_requirement_invalid"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    if require_authenticated_source:
        collection_origin = "local_import" if backend == "local" else "generic_remote_transfer"
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["authenticated_source_required_for_project_collection"],
                "collection_origin": collection_origin,
                "source_issuance_authenticated": False,
            },
            execution_allowed=False,
            execute_requested=execute_requested,
            extra={
                "details": {
                    "collection": {
                        "collection_origin": collection_origin,
                        "source_issuance_authenticated": False,
                    }
                }
            },
        )
    if engine == "gaussian":
        return _project_facade_gaussian_analyze(
            arguments,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
            backend=backend,
            execute_requested=execute_requested,
        )
    if engine == "vasp":
        return _project_facade_vasp_analyze(
            arguments,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
            backend=backend,
            execute_requested=execute_requested,
        )
    if engine != "md":
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["md_analysis_engine_required"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    if backend == "local":
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["md_gromacs_remote_backend_required"],
                "warnings": ["GROMACS 分析只调用集群软件, 不在本机安装或执行 GROMACS。"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="analyze_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    arguments = normalized_arguments
    execution_mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    read_only_remote_analysis = execution_mode in {
        ExecutionMode.ASSIST,
        ExecutionMode.REPRODUCIBLE,
    }
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    analysis_source = optional_string(arguments.get("analysis_source_path"))
    analysis_index = optional_string(arguments.get("analysis_index_path"))
    output_name = optional_string(arguments.get("analysis_output_name"))
    remote_paths = [
        path
        for path in (remote_workdir, arguments.get("tpr_path"), analysis_source, analysis_index)
        if optional_string(path)
    ]
    lease_block = None
    if not read_only_remote_analysis:
        lease_block = _project_facade_remote_lease_block(
            arguments,
            project_root=project_root,
            engine=engine,
            operation="analyze",
            remote_paths=remote_paths,
        )
    if lease_block is not None:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=lease_block,
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    internal_authorization: JsonDict | None = None
    if (
        execute_requested
        and backend != "local"
        and not read_only_remote_analysis
        and not optional_string(arguments.get("authorization_ticket_path"))
    ):
        internal_authorization = issue_project_operation_ticket(
            arguments,
            action="md_engine_gromacs_run",
            engine="md",
            operation="analyze",
            target=optional_string(arguments.get("target")),
            remote_paths=remote_paths,
            expected_artifacts=[output_name] if output_name else [],
            command_candidates=["md_engine_gromacs_run", "analyze", "gmx"],
        )
        if internal_authorization.get("status") != "authorized":
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated={
                    "status": "blocked",
                    "blockers": list(
                        internal_authorization.get("blockers") or ["project_lease_required"]
                    ),
                    "authorization": internal_authorization,
                },
                execution_allowed=False,
                execute_requested=execute_requested,
                extra={"internal_authorization": internal_authorization},
            )
        arguments["authorization_ticket_path"] = internal_authorization["ticket_path"]

    engine_result = _project_facade_engine_call(
        engine=engine,
        action="analyze",
        arguments=arguments,
    )
    extra: JsonDict = {}
    result_payload = _project_facade_result_payload(engine_result)
    execution = result_payload.get("execution")
    if isinstance(execution, dict) and execution.get("status") == "failed":
        extra["gromacs_execution"] = {
            key: execution[key]
            for key in (
                "status",
                "failure_class",
                "exit_code",
                "stdout",
                "stderr",
                "duration_seconds",
            )
            if key in execution
        }
    if (
        execute_requested
        and backend != "local"
        and remote_workdir
        and output_name
        and str(result_payload.get("status") or "").lower() in {"ok", "completed"}
    ):
        local_dir_value = optional_string(arguments.get("local_dir")) or str(
            project_root / ".chem-compute" / "analysis" / task_id
        )
        local_dir, local_dir_error = _project_facade_resolve_local_path(
            local_dir_value,
            project_root=project_root,
            field="local_dir",
        )
        if local_dir_error is not None or local_dir is None:
            engine_result = {
                **engine_result,
                "result": {
                    **result_payload,
                    "status": "blocked",
                    "blockers": [
                        *list(result_payload.get("blockers") or []),
                        *(
                            list(local_dir_error.get("blockers") or ["local_dir_invalid"])
                            if local_dir_error
                            else ["local_dir_invalid"]
                        ),
                    ],
                },
            }
        else:
            transfer_arguments = dict(arguments)
            transfer_arguments["artifact_names"] = [output_name]
            engine_result, collection, handoff = _project_facade_collect_gromacs_artifacts(
                engine_result,
                arguments=transfer_arguments,
                project_root=project_root,
                local_dir=local_dir,
                remote_workdir=remote_workdir,
            )
            analysis_result = _project_facade_result_payload(engine_result).get(
                "analysis_result", result_payload.get("analysis_result", {})
            )
            analysis_result = _project_facade_gromacs_plot_result(
                analysis_result, collection=collection
            )
            if analysis_result.get("output_binding_error"):
                engine_result = {
                    **engine_result,
                    "status": "blocked",
                    "result_status": "blocked",
                    "result": {
                        "status": "blocked",
                        "blockers": [analysis_result["output_binding_error"]],
                    },
                }
            extra.update(
                {
                    **{
                        key: analysis_result[key]
                        for key in (
                            "output_identity",
                            "output_origin",
                            "parser_contract",
                            "analysis_input_identity",
                            "parser_parameters",
                        )
                        if key in analysis_result
                    },
                    "gromacs_analysis": collection,
                    "analysis_handoff": handoff,
                    "analysis_result": analysis_result,
                    "analysis_feedback": _project_facade_gromacs_analysis_feedback(
                        analysis_result,
                        collection_status=collection.get("collection_status"),
                        scientific_warnings=list(
                            _project_facade_result_payload(engine_result).get(
                                "scientific_warnings", []
                            )
                        ),
                    ),
                    "analyze_executed": bool(engine_result.get("side_effects_executed")),
                }
            )
    elif result_payload.get("analysis_result") is not None:
        extra["analysis_result"] = result_payload["analysis_result"]
        extra["analysis_feedback"] = _project_facade_gromacs_analysis_feedback(
            result_payload["analysis_result"],
            collection_status="not_transferred",
            scientific_warnings=list(result_payload.get("scientific_warnings") or []),
        )
    if internal_authorization:
        extra["internal_authorization"] = internal_authorization
    return _project_facade_projection(
        action="analyze",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=engine_result,
        execution_allowed=lease_block is None,
        execute_requested=execute_requested,
        extra=extra or None,
    )


def _project_facade_vasp_analyze(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
    execute_requested: bool,
) -> JsonDict:
    """Inspect local or collected VASP outputs without scientific promotion."""

    execute_requested = execute_requested and arguments.get("dry_run") is not True
    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="analyze_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    arguments = normalized_arguments
    execution_mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    read_only_remote_collection = execution_mode in {
        ExecutionMode.ASSIST,
        ExecutionMode.REPRODUCIBLE,
    }
    analysis_kind = optional_string(arguments.get("analysis_kind")) or "output"
    if analysis_kind not in {"output", "convergence", "dos"}:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["vasp_output_analysis_kind_required"],
                "supported_analysis_kinds": ["output", "convergence", "dos"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    normalized_backend = str(backend or "local").strip().lower()
    if (
        execute_requested
        and read_only_remote_collection
        and normalized_backend in {"remote", "vasp", "vasp-slurm", "vasp_slurm"}
        and not arguments.get("vasp_output_dir")
    ):
        from vasp_retained_collection import (
            assert_retained_vasp_collection_unchanged,
            load_retained_vasp_collection,
        )

        try:
            retained = load_retained_vasp_collection(arguments)
            if retained is not None:
                output_dir, collection, binding = retained
                parsed = _project_facade_vasp_parse_local_outputs(
                    arguments,
                    project_root=project_root,
                    task_id=task_id,
                    workdir=workdir,
                    output_dir=output_dir,
                    backend=backend,
                    execute_requested=execute_requested,
                    collection=collection,
                )
                assert_retained_vasp_collection_unchanged(arguments, binding)
                parsed.update(
                    _retained_vasp_collection_pin=binding,
                    execution_performed=False,
                    side_effects_executed=False,
                    mutating_side_effects_executed=False,
                    collect_executed=False,
                )
                return parsed
        except (ValueError, OSError) as exc:
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="vasp",
                workdir=workdir,
                backend=backend,
                delegated={"status": "blocked", "blockers": [str(exc)]},
                execution_allowed=False,
                execute_requested=execute_requested,
                extra={"output_identity": {}, "output_origin": None},
            )
    if normalized_backend == "local":
        output_dir_value = optional_string(arguments.get("vasp_output_dir")) or str(workdir)
        output_dir = Path(output_dir_value).resolve(strict=False)
        if not output_dir.is_dir():
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="vasp",
                workdir=workdir,
                backend=backend,
                delegated={"status": "blocked", "blockers": ["vasp_output_dir_missing"]},
                execution_allowed=False,
                execute_requested=execute_requested,
            )
        return _project_facade_vasp_parse_local_outputs(
            arguments,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
            output_dir=output_dir,
            backend=backend,
            execute_requested=execute_requested,
        )

    if normalized_backend not in {"remote", "vasp", "vasp-slurm", "vasp_slurm"}:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": ["vasp_remote_backend_required"]},
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    remote_workdir = optional_string(arguments.get("remote_workdir"))
    if not remote_workdir:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": ["remote_workdir_required"]},
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    requested_artifact_names = arguments.get("artifact_names")
    if read_only_remote_collection and not requested_artifact_names:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["vasp_artifact_names_required_for_read_only_collection"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    artifact_names = [
        str(name)
        for name in requested_artifact_names
        or ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml", "vasp.err", "INCAR"]
    ]
    if not artifact_names or any(
        invalid_remote_artifact_pattern(name) or PurePosixPath(name).name != name
        for name in artifact_names
    ):
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": ["vasp_artifact_names_invalid"]},
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    local_dir_value = optional_string(arguments.get("local_dir")) or str(
        project_root / ".chem-compute" / "vasp" / task_id
    )
    local_dir, local_dir_error = _project_facade_resolve_local_path(
        local_dir_value,
        project_root=project_root,
        field="local_dir",
    )
    if local_dir_error is not None or local_dir is None:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=local_dir_error or {"status": "blocked", "blockers": ["local_dir_invalid"]},
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    lease_block: JsonDict | None = None
    if not read_only_remote_collection:
        lease_block = _project_facade_remote_lease_block(
            arguments,
            project_root=project_root,
            engine="vasp",
            operation="analyze",
            remote_paths=[remote_workdir],
        )
        if lease_block is not None:
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="vasp",
                workdir=workdir,
                backend=backend,
                delegated=lease_block,
                execution_allowed=False,
                execute_requested=execute_requested,
            )

    collect_arguments: JsonDict = {
        "backend": normalized_backend,
        "target": optional_string(arguments.get("target")),
        "remote_workdir": remote_workdir,
        "local_dir": str(local_dir),
        "artifact_names": artifact_names,
        "dry_run": not execute_requested,
        "timeout_seconds": arguments.get("timeout_seconds") or 600,
        "resources": dict(arguments.get("resources") or {}),
        "execute": execute_requested,
    }
    internal_authorization: JsonDict | None = None
    if (
        execute_requested
        and not read_only_remote_collection
        and not optional_string(arguments.get("authorization_ticket_path"))
    ):
        internal_authorization = issue_project_operation_ticket(
            arguments,
            action="remote_collect_vasp_artifacts",
            engine="vasp",
            operation="analyze",
            target=optional_string(arguments.get("target")),
            remote_paths=[remote_workdir],
            expected_artifacts=artifact_names,
            command_candidates=["remote_collect_vasp_artifacts", "vasp_diagnose_convergence"],
        )
        if internal_authorization.get("status") != "authorized":
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="vasp",
                workdir=workdir,
                backend=backend,
                delegated={
                    "status": "blocked",
                    "blockers": list(
                        internal_authorization.get("blockers") or ["project_lease_required"]
                    ),
                    "authorization": internal_authorization,
                },
                execution_allowed=False,
                execute_requested=execute_requested,
                extra={"internal_authorization": internal_authorization},
            )
        collect_arguments["authorization_ticket_path"] = internal_authorization["ticket_path"]
    elif optional_string(arguments.get("authorization_ticket_path")):
        collect_arguments["authorization_ticket_path"] = arguments["authorization_ticket_path"]
    if not execute_requested:
        target_tools = [
            {
                "server": "remote-transfer",
                "tool": "remote_transfer_get",
                "arguments": {
                    "target": optional_string(arguments.get("target")),
                    "remote_path": posixpath.join(remote_workdir, name),
                    "local_path": str(local_dir / name),
                    "allowed_local_root": str(local_dir),
                },
            }
            for name in artifact_names
        ]
        if not read_only_remote_collection:
            target_tools = [
                {
                    "server": "remote-transfer",
                    "tool": "remote_collect_vasp_artifacts",
                    "arguments": collect_arguments,
                }
            ]
        planned = {
            "status": "planned",
            "call_status": "ok",
            "result_status": "planned",
            "result": {
                "status": "planned",
                "target_tool": target_tools[0],
                "target_tools": target_tools,
                "collection_strategy": (
                    "per_file_remote_transfer"
                    if read_only_remote_collection
                    else "authorized_remote_archive"
                ),
            },
        }
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=planned,
            execution_allowed=True,
            execute_requested=False,
            extra=(
                {"internal_authorization": internal_authorization}
                if internal_authorization
                else None
            ),
        )
    collect_delegated = (
        _project_facade_collect_vasp_read_only_outputs(
            arguments=arguments,
            project_root=project_root,
            local_dir=local_dir,
            remote_workdir=remote_workdir,
            expected_artifacts=artifact_names,
        )
        if read_only_remote_collection
        else lifecycle_delegate_tool(
            server="remote-transfer",
            tool="remote_collect_vasp_artifacts",
            arguments=collect_arguments,
        )
    )
    collection, collection_blockers = _project_facade_collect_vasp_outputs(
        collect_delegated,
        project_root=project_root,
        local_dir=local_dir,
        remote_workdir=remote_workdir,
        expected_artifacts=artifact_names,
        target=optional_string(arguments.get("target")),
        create_observation=read_only_remote_collection,
    )
    if collection_blockers:
        blocked = {
            **collect_delegated,
            "status": "blocked",
            "result_status": "blocked",
            "result": {
                **_project_facade_result_payload(collect_delegated),
                "status": "blocked",
                "blockers": collection_blockers,
            },
        }
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=blocked,
            execution_allowed=False,
            execute_requested=execute_requested,
            extra={
                "vasp_collection": collection,
                **(
                    {"internal_authorization": internal_authorization}
                    if internal_authorization
                    else {}
                ),
            },
        )
    return _project_facade_vasp_parse_local_outputs(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        output_dir=local_dir,
        backend=backend,
        execute_requested=execute_requested,
        collection=collection,
        internal_authorization=internal_authorization,
    )


def _project_facade_vasp_parse_local_outputs(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    output_dir: Path,
    backend: str,
    execute_requested: bool,
    collection: JsonDict | None = None,
    internal_authorization: JsonDict | None = None,
) -> JsonDict:
    from output_identity import verified_output_snapshot

    names = ("OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml", "vasp.err", "INCAR", "runbook.md")
    try:
        with verified_output_snapshot(
            [output_dir / name for name in names], collection=collection
        ) as snapshot:
            result = _project_facade_vasp_parse_snapshot(
                arguments,
                project_root=project_root,
                task_id=task_id,
                workdir=workdir,
                output_dir=snapshot.directory,
                backend=backend,
                execute_requested=execute_requested,
                collection=collection,
                internal_authorization=internal_authorization,
            )
            geometry = snapshot.directory / "CONTCAR"
            if (
                not _project_facade_delegated_blocked(result)
                and geometry.is_file()
                and 0 < geometry.stat().st_size <= 2_000_000
            ):
                result["visualization_structures"] = [
                    {
                        "role": "observed",
                        "format": "vasp",
                        "source_name": "CONTCAR",
                        "data": geometry.read_text(encoding="utf-8"),
                    }
                ]
        if collection is not None:
            # Keep a verified collection even when the parser reports a blocker;
            # a later analysis may use another supported analysis kind.
            result["vasp_collection"] = collection
        if not _project_facade_delegated_blocked(result):
            history = (
                result.get("analysis_result", {})
                .get("oszicar_summary", {})
                .get("electronic_history", {})
            )
            result.update(
                output_identity=snapshot.identity,
                output_origin=snapshot.origin,
                parser_contract="chem.compute.vasp.output.v2",
                parser_parameters={
                    **{
                        key: arguments[key]
                        for key in ("analysis_kind", "dos_projection", "dos_elements")
                        if key in arguments
                    },
                    **(
                        {
                            "electronic_history_parser": {
                                key: history.get(key)
                                for key in ("schema_version", "status", "upstream_versions")
                            }
                        }
                        if history
                        else {}
                    ),
                },
            )
        return result
    except (ValueError, OSError) as exc:
        code = (
            str(exc)
            if isinstance(exc, ValueError) and str(exc).startswith("output_")
            else "output_snapshot_failed"
        )
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": [code]},
            execution_allowed=False,
            execute_requested=execute_requested,
            extra={"output_identity": {}, "output_origin": None},
        )


def _project_facade_vasp_parse_snapshot(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    output_dir: Path,
    backend: str,
    execute_requested: bool,
    collection: JsonDict | None = None,
    internal_authorization: JsonDict | None = None,
) -> JsonDict:
    from project_tasks import latest_task

    task_context = (
        latest_task({"project_root": str(project_root), "task_id": task_id})
        if os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
        else None
    )
    saved_incar = ((task_context or {}).get("input_identity", {}).get("INCAR") or {}).get("text")
    diagnosis = lifecycle_delegate_tool(
        server="vasp",
        tool="vasp_diagnose_convergence",
        arguments={
            "workdir": str(output_dir),
            **({"incar_text": saved_incar} if saved_incar else {}),
            **(
                {"task_type": arguments["task_family"]}
                if optional_string(arguments.get("task_family"))
                else {}
            ),
        },
    )
    if _project_facade_delegated_blocked(diagnosis):
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=diagnosis,
            execution_allowed=backend != "remote" or collection is not None,
            execute_requested=execute_requested,
        )
    result = _project_facade_result_payload(diagnosis)
    oszicar_path = output_dir / "OSZICAR"
    oszicar: JsonDict = {}
    if oszicar_path.is_file():
        oszicar_delegated = lifecycle_delegate_tool(
            server="vasp",
            tool="vasp_parse_oszicar",
            arguments={"path": str(oszicar_path)},
        )
        if not _project_facade_delegated_blocked(oszicar_delegated):
            oszicar = _project_facade_result_payload(oszicar_delegated)
    analysis_result, scientific_warnings = _project_facade_vasp_analysis_result(
        result,
        oszicar=oszicar,
        output_dir=output_dir,
    )
    if arguments.get("analysis_kind") == "dos":
        analysis_result["analysis_kind"] = "dos"
        xml = output_dir / "vasprun.xml"
        digest = next(
            (
                item.get("local_sha256")
                for item in (collection or {}).get("artifacts", [])
                if item.get("name") == "vasprun.xml"
            ),
            None,
        )
        if not digest and xml.is_file():
            digest = file_sha256(xml)
        dos_result = lifecycle_delegate_tool(
            server="vasp",
            tool="vasp_parse_dos",
            arguments={
                "path": str(xml),
                "source_sha256": digest or "0" * 64,
                "projection": arguments.get("dos_projection", "total"),
                "elements": arguments.get("dos_elements", []),
            },
        )
        dos_payload = _project_facade_result_payload(dos_result)
        if not _project_facade_delegated_blocked(dos_result) and isinstance(
            dos_payload.get("plot_data"), dict
        ):
            analysis_result["plot_data"] = dos_payload["plot_data"]
            analysis_result["observations"].append("vasp_dos_raw_curves_observed")
            # These files/metrics are not required to read DOS from a complete XML.
            # Keep their absence in files/diagnosis, without treating it as a plot failure.
            scientific_warnings = [
                code
                for code in scientific_warnings
                if code
                not in {
                    "vasp_contcar_missing",
                    "vasp_force_missing",
                    "vasp_energy_missing",
                    "vasp_output_missing",
                }
            ]
            scientific_warnings.append("vasp_dos_settings_not_evaluated")
            if analysis_result.get("convergence", {}).get("status") not in {
                "converged",
                "not_converged",
            }:
                scientific_warnings.append("vasp_dos_convergence_not_evaluated")
        else:
            scientific_warnings = sorted(set([*scientific_warnings, "vasp_dos_unavailable"]))
            analysis_result["dos_diagnostic"] = (
                dos_payload.get("reason") or "vasp_dos_parser_failed"
            )
        analysis_result["scientific_warnings"] = scientific_warnings
    enriched = {
        **diagnosis,
        "side_effects_executed": bool(collection),
        "result": {
            **result,
            **analysis_result,
            "scientific_warnings": scientific_warnings,
        },
    }
    extra: JsonDict = {
        "analysis_result": analysis_result,
        "analysis_feedback": _project_facade_vasp_analysis_feedback(
            analysis_result,
            scientific_warnings=scientific_warnings,
        ),
    }
    if collection is not None:
        extra["vasp_collection"] = collection
    if internal_authorization is not None:
        extra["internal_authorization"] = internal_authorization
    return _project_facade_projection(
        action="analyze",
        project_root=project_root,
        task_id=task_id,
        engine="vasp",
        workdir=workdir,
        backend=backend,
        delegated=enriched,
        execution_allowed=True,
        execute_requested=execute_requested,
        extra=extra,
    )


def _project_facade_preflight_vasp_submission_collection(
    submission_output: object,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    requested_target: str | None,
    requested_remote_workdir: str | None,
    project_task_record: JsonDict | None,
) -> tuple[str, str]:
    """Bind a facade-selected original collection to the signed submission source."""

    from servers.vasp_submission_outputs import SubmissionOutputsRequest
    from vasp_submission_factory import build_vasp_submission_output_source

    request = SubmissionOutputsRequest.model_validate(submission_output)
    if request.operation != "collect" or request.parse_source != "remote":
        raise ValueError("project collection requires the original remote collect operation")
    source = build_vasp_submission_output_source(request.submission)
    source_project = source.project_root
    if source_project is None or source_project.resolve(strict=True) != project_root.resolve(
        strict=True
    ):
        raise ValueError("original VASP submission belongs to a different project")
    source_workdir = Path(request.submission.submission_locator).resolve(strict=True)
    if source_workdir != workdir.resolve(strict=True):
        raise ValueError("original VASP submission belongs to a different project task directory")
    native = source.submission.runner_result
    if native is None or native.run_handle is None:
        raise ValueError("original VASP submission run identity is unavailable")
    handle = native.run_handle
    if (
        not handle.task_id
        or source.submission.saga.task_key != handle.task_id
        or handle.remote_execution_binding is None
        or not handle.external_id
    ):
        raise ValueError("original VASP submission run identity is inconsistent")
    binding = handle.remote_execution_binding
    target = normalize_remote_target(binding.transport_target)
    remote_workdir = binding.remote_workdir
    if requested_target is not None and normalize_remote_target(requested_target) != target:
        raise ValueError("requested target does not match the original VASP submission")
    if requested_remote_workdir is not None and requested_remote_workdir != remote_workdir:
        raise ValueError("requested remote workdir does not match the original VASP submission")
    if not isinstance(project_task_record, dict):
        raise ValueError("current project task record is unavailable")
    if project_task_record.get("submission_uncertain") is True:
        raise ValueError("current project submission result is uncertain")
    task_context = project_task_record.get("context")
    task_workdir = task_context.get("workdir") if isinstance(task_context, dict) else None
    task_target = task_context.get("target") if isinstance(task_context, dict) else None
    task_remote_workdir = (
        task_context.get("remote_workdir") if isinstance(task_context, dict) else None
    )
    task_job_ids = project_task_record.get("job_ids")
    if not isinstance(task_context, dict):
        raise ValueError("current project task context is unavailable")
    if (
        project_task_record.get("project_root") != str(project_root.resolve(strict=True))
        or project_task_record.get("task_id") != task_id
        or task_context.get("engine") != "vasp"
    ):
        raise ValueError("current project task identity does not match the original submission")
    if (
        not isinstance(task_workdir, str)
        or not isinstance(task_target, str)
        or Path(task_workdir).resolve(strict=True) != source_workdir
        or normalize_remote_target(task_target) != target
        or task_remote_workdir != remote_workdir
        or not isinstance(task_job_ids, list)
        or handle.external_id not in task_job_ids
    ):
        raise ValueError("current project task record does not bind the original VASP run")
    return target, remote_workdir


def _project_facade_collect_vasp_outputs(
    delegated: JsonDict,
    *,
    project_root: Path,
    local_dir: Path,
    remote_workdir: str,
    expected_artifacts: list[str],
    target: str | None = None,
    create_observation: bool = False,
) -> tuple[JsonDict, list[str]]:
    result = _project_facade_result_payload(delegated)
    blockers: list[str] = []
    delegated_blockers = delegated.get("blockers")
    if isinstance(delegated_blockers, list):
        blockers.extend(str(item) for item in delegated_blockers)
    result_blockers = result.get("blockers")
    if isinstance(result_blockers, list):
        blockers.extend(str(item) for item in result_blockers)
    if delegated.get("call_status") not in {None, "ok"}:
        blockers.append("vasp_output_collection_failed")
    result_status = str(result.get("status") or delegated.get("result_status") or "").lower()
    if result_status in {"block", "blocked", "error", "failed"}:
        blockers.append("vasp_output_collection_failed")
    artifacts = result.get("artifacts")
    if not isinstance(artifacts, list):
        manifest = result.get("artifact_manifest")
        artifacts = manifest.get("present") if isinstance(manifest, dict) else []
    collected: list[JsonDict] = []
    expected = set(expected_artifacts)
    for item in artifacts if isinstance(artifacts, list) else []:
        if not isinstance(item, dict):
            blockers.append("vasp_artifact_manifest_invalid")
            continue
        name = optional_string(item.get("name"))
        if not name or name not in expected or invalid_remote_artifact_pattern(name):
            blockers.append("vasp_artifact_not_declared")
            continue
        raw_path = optional_string(item.get("local_path")) or optional_string(item.get("path"))
        if not raw_path:
            continue
        path = Path(raw_path).resolve(strict=False)
        if not path.is_relative_to(local_dir) or not path.is_relative_to(project_root):
            blockers.append("vasp_artifact_outside_project")
            continue
        if not path.exists():
            continue
        try:
            byte_size, local_sha256 = _project_facade_readback_file_facts(path)
        except (OSError, ValueError):
            blockers.append("vasp_artifact_readback_failed")
            continue
        for field in ("sha256", "local_sha256"):
            declared = optional_string(item.get(field))
            if declared and declared.lower() != local_sha256.lower():
                blockers.append("vasp_artifact_hash_mismatch")
        declared_size = item.get("size", item.get("byte_size"))
        if declared_size is not None and (
            type(declared_size) is not int or declared_size != byte_size
        ):
            blockers.append("vasp_artifact_size_mismatch")
        remote_sha256 = optional_string(item.get("remote_sha256"))
        if remote_sha256 and remote_sha256.lower() != local_sha256.lower():
            blockers.append("vasp_artifact_hash_mismatch")
        collected.append(
            {
                "name": name,
                "local_path": str(path),
                "remote_path": posixpath.join(remote_workdir, name),
                "local_sha256": local_sha256,
                "remote_sha256": remote_sha256,
                "size": byte_size,
            }
        )
    if not collected:
        blockers.append("vasp_outputs_missing_after_collection")
    observation: JsonDict | None = None
    collected_names = [item["name"] for item in collected]
    if create_observation and not blockers:
        if (
            len(collected_names) != len(expected_artifacts)
            or len(set(collected_names)) != len(collected_names)
            or set(collected_names) != set(expected_artifacts)
        ):
            blockers.append("vasp_collection_artifact_set_mismatch")
        elif any(
            not item["remote_sha256"]
            or re.fullmatch(r"[0-9a-f]{64}", str(item["remote_sha256"])) is None
            for item in collected
        ):
            blockers.append("vasp_collection_remote_hash_missing")
        else:
            try:
                observation = RemoteCollectionObservationV1.issue(
                    engine="vasp",
                    target=normalize_remote_target(target),
                    resolved_remote_workdir=optional_string(result.get("remote_workdir"))
                    or remote_workdir,
                    requested_artifacts=[
                        {"name": name, "role": "raw_output"} for name in expected_artifacts
                    ],
                    artifacts=[
                        {
                            "name": item["name"],
                            "role": "raw_output",
                            "byte_size": item["size"],
                            "local_sha256": item["local_sha256"],
                            "remote_sha256": item["remote_sha256"],
                        }
                        for item in collected
                    ],
                ).model_dump(mode="json")
            except (TypeError, ValueError, ValidationError):
                blockers.append("vasp_collection_observation_invalid")
    collection = {
        "collection_status": "completed" if not blockers else "failed",
        "expected": expected_artifacts,
        "missing": sorted(expected - set(collected_names)),
        "artifacts": collected,
        "local_dir": str(local_dir),
        "remote_workdir": remote_workdir,
        "hash_verification": "sha256",
    }
    if observation is not None and not blockers:
        collection["collection_observation"] = observation
    return collection, sorted(set(blockers))


def _project_facade_collect_vasp_read_only_outputs(
    *,
    arguments: JsonDict,
    project_root: Path,
    local_dir: Path,
    remote_workdir: str,
    expected_artifacts: list[str],
) -> JsonDict:
    """Read declared VASP outputs one file at a time without remote writes."""

    target = optional_string(arguments.get("target"))
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    resolved_workdir_result = resolve_remote_transfer_source(
        target,
        remote_workdir,
        timeout_seconds=timeout_seconds,
        remote_root=optional_string(arguments.get("remote_root")),
        scan_descendants=False,
    )
    if resolved_workdir_result.get("status") != "completed" or not resolved_workdir_result.get(
        "path"
    ):
        return {
            "status": "blocked",
            "result": {
                "status": "blocked",
                "blockers": ["remote_workdir_resolution_failed"],
                "resolve_result": resolved_workdir_result,
            },
            "side_effects_executed": False,
            "mutating_side_effects_executed": False,
        }
    resolved_workdir = str(resolved_workdir_result["path"])
    local_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[JsonDict] = []
    blockers: list[str] = []
    transfer_results: list[JsonDict] = []

    for name in expected_artifacts:
        remote_path = posixpath.join(remote_workdir, name)
        resolved_result = resolve_remote_transfer_source(
            target,
            remote_path,
            timeout_seconds=timeout_seconds,
            remote_root=optional_string(arguments.get("remote_root")),
        )
        if resolved_result.get("status") != "completed" or not resolved_result.get("path"):
            blockers.append(f"remote_artifact_resolution_failed:{name}")
            continue
        resolved_remote_path = str(resolved_result["path"])
        if not remote_path_under(resolved_remote_path, resolved_workdir):
            blockers.append(f"remote_artifact_outside_workdir:{name}")
            continue
        if is_remote_sensitive_content_name(resolved_remote_path):
            blockers.append(f"remote_sensitive_content_forbidden:{name}")
            continue

        local_path = (local_dir / name).resolve(strict=False)
        if not local_path.is_relative_to(local_dir) or not local_path.is_relative_to(project_root):
            blockers.append(f"vasp_local_artifact_outside_project:{name}")
            continue
        if local_path.exists():
            blockers.append(f"vasp_local_artifact_exists:{name}")
            continue

        transfer = remote_transfer_get(
            {
                "target": target,
                "remote_root": optional_string(arguments.get("remote_root")),
                "remote_path": resolved_remote_path,
                "local_path": str(local_path),
                "allowed_local_root": str(local_dir),
                "method": "scp",
                "create_parents": True,
                "timeout_seconds": timeout_seconds,
                **(
                    {"max_bytes": arguments["_observation_max_bytes"]}
                    if "_observation_max_bytes" in arguments
                    else {}
                ),
                "expected_outputs": [str(local_path)],
            }
        )
        transfer_results.append(transfer)
        transfer_status = str(transfer.get("status") or "").lower()
        if transfer_status not in {"completed", "ok"} or not local_path.is_file():
            blockers.append(f"vasp_artifact_transfer_failed:{name}")
            continue

        checksum = remote_checksum(
            {
                "location": "remote",
                "remote_root": optional_string(arguments.get("remote_root")),
                "target": target,
                "path": resolved_remote_path,
                "algorithm": "sha256",
                "timeout_seconds": timeout_seconds,
            }
        )
        checksum_parts = str(checksum.get("stdout") or "").strip().split()
        remote_sha256 = checksum_parts[0].lower() if checksum_parts else None
        local_sha256 = file_sha256(local_path)
        if (
            checksum.get("status") not in {"completed", "ok"}
            or remote_sha256 is None
            or re.fullmatch(r"[0-9a-f]{64}", remote_sha256) is None
        ):
            blockers.append(f"vasp_artifact_hash_read_failed:{name}")
            continue
        if remote_sha256 != local_sha256.lower():
            blockers.append(f"vasp_artifact_hash_mismatch:{name}")
            continue
        try:
            byte_size, readback_sha256 = _project_facade_readback_file_facts(local_path)
        except (OSError, ValueError):
            blockers.append(f"vasp_artifact_readback_failed:{name}")
            continue
        if readback_sha256 != remote_sha256:
            blockers.append(f"vasp_artifact_readback_hash_mismatch:{name}")
            continue
        transfer_artifacts = transfer.get("artifacts")
        transfer_size = (
            transfer_artifacts[0].get("size")
            if isinstance(transfer_artifacts, list)
            and transfer_artifacts
            and isinstance(transfer_artifacts[0], dict)
            else None
        )
        if transfer_size is not None and (
            type(transfer_size) is not int or transfer_size != byte_size
        ):
            blockers.append(f"vasp_artifact_size_mismatch:{name}")
            continue
        artifacts.append(
            {
                "name": name,
                "path": str(local_path),
                "local_sha256": readback_sha256,
                "remote_sha256": remote_sha256,
                "size": byte_size,
                "transfer_status": transfer_status,
            }
        )

    status = (
        "collected" if not blockers and len(artifacts) == len(expected_artifacts) else "blocked"
    )
    return {
        "status": "ok" if status == "collected" else "blocked",
        "result": {
            "status": status,
            "backend": str(arguments.get("backend") or "remote").lower(),
            "remote_workdir": resolved_workdir,
            "local_dir": str(local_dir),
            "artifacts": artifacts,
            "blockers": sorted(set(blockers)),
            "transfers": transfer_results,
            "collection_strategy": "per_file_remote_transfer",
            "remote_archive_strategy": None,
        },
        "side_effects_executed": bool(transfer_results),
        "mutating_side_effects_executed": False,
    }


def _project_facade_vasp_analysis_result(
    diagnosis: JsonDict,
    *,
    oszicar: JsonDict,
    output_dir: Path,
) -> tuple[JsonDict, list[str]]:
    outcar = (
        diagnosis.get("outcar_summary") if isinstance(diagnosis.get("outcar_summary"), dict) else {}
    )
    convergence = (
        diagnosis.get("convergence") if isinstance(diagnosis.get("convergence"), dict) else {}
    )
    files = {
        name: (output_dir / name).is_file()
        for name in ("OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml", "vasp.err")
    }
    energy = outcar.get("total_energy_ev")
    if energy is None:
        energy = oszicar.get("last_free_energy")
    max_force = outcar.get("max_force_ev_per_ang")
    warnings: list[str] = []
    if not files["OUTCAR"] and not files["OSZICAR"]:
        warnings.append("vasp_output_missing")
    if not files["CONTCAR"]:
        warnings.append("vasp_contcar_missing")
    if not files["vasprun.xml"]:
        warnings.append("vasp_vasprun_missing")
    if energy is None:
        warnings.append("vasp_energy_missing")
    if max_force is None:
        warnings.append("vasp_force_missing")
    if (
        convergence.get("status") == "not_converged"
        or diagnosis.get("failure_class") == "completed_without_required_accuracy"
    ):
        warnings.append("vasp_not_converged")
    if outcar.get("nelm_reached"):
        warnings.append("vasp_electronic_not_converged")
    if outcar.get("error_markers"):
        warnings.append("vasp_runtime_error")
    observations: list[str] = []
    if energy is not None:
        observations.append(f"vasp_energy_ev:{energy}")
    if max_force is not None:
        observations.append(f"vasp_max_force_ev_per_ang:{max_force}")
    if convergence.get("status"):
        observations.append(f"vasp_convergence:{convergence['status']}")
    if files["CONTCAR"]:
        observations.append("vasp_final_structure_observed")
    return (
        {
            "energy_ev": energy,
            "max_force_ev_per_ang": max_force,
            "convergence": convergence,
            "failure_class": diagnosis.get("failure_class"),
            "outcar_summary": outcar,
            "oszicar_summary": oszicar,
            "files": files,
            "observations": observations,
            "scientific_warnings": sorted(set(warnings)),
            "qualification_ceiling": "engineering_validation",
        },
        sorted(set(warnings)),
    )


def _project_facade_vasp_analysis_feedback(
    analysis_result: JsonDict,
    *,
    scientific_warnings: list[str],
) -> JsonDict:
    convergence = (
        analysis_result.get("convergence")
        if isinstance(analysis_result.get("convergence"), dict)
        else {}
    )
    return {
        "status": "observed" if not scientific_warnings else "review",
        "observations": list(analysis_result.get("observations") or []),
        "possible_explanation": (
            "VASP 输出提供了能量、力或收敛状态的工程观察; 这些观察仍取决于方法、结构、参考态和采样条件。"
        ),
        "experiment_correspondence": "可与实验能量、结构变化、力学趋势或反应现象进行条件化对照。",
        "uncertainty": sorted(
            set(
                [
                    *scientific_warnings,
                    "method_structure_and_reference_state_not_independently_reviewed",
                    "parser_success_and_convergence_markers_are_not_scientific_qualification",
                ]
            )
        ),
        "next_steps": [
            "核对任务类型、交换相关方法、结构和参考态",
            "检查 OUTCAR/OSZICAR/CONTCAR/vasprun.xml 是否完整并复核收敛证据",
            "需要文章或正式证据时再进入严格结果资格和 claim 流程",
        ],
        "convergence_status": convergence.get("status"),
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def _project_facade_gaussian_parse_snapshot(
    path: Path,
    *,
    parser_tool: str,
    max_bytes: object = None,
    collection: JsonDict | None = None,
) -> JsonDict:
    from output_identity import verified_output_snapshot

    try:
        with verified_output_snapshot([path], collection=collection) as snapshot:
            delegated = lifecycle_delegate_tool(
                server="gaussian",
                tool=parser_tool,
                arguments={
                    "path": str(snapshot.directory / path.name),
                    "use_cclib": True,
                    **({"max_bytes": max_bytes} if max_bytes is not None else {}),
                },
            )
        if not _project_facade_delegated_blocked(delegated):
            parsed = _project_facade_result_payload(delegated).get("parsed", {})
            cclib = parsed.get("cclib", {}) if isinstance(parsed, dict) else {}
            geometry_xyz = cclib.get("geometry_xyz") if isinstance(cclib, dict) else None
            delegated["output_binding"] = {
                "output_identity": snapshot.identity,
                "output_origin": snapshot.origin,
                "parser_contract": "chem.compute.gaussian.text-summary.v3",
                "parser_parameters": {"max_bytes": max_bytes},
                "structure_preview_unavailable": not bool(geometry_xyz),
                "visualization_structures": [
                    {
                        "role": "observed",
                        "format": "xyz",
                        "source_name": path.name,
                        "data": geometry_xyz,
                    }
                ]
                if geometry_xyz
                else [],
            }
        return delegated
    except (ValueError, OSError) as exc:
        code = (
            str(exc)
            if isinstance(exc, ValueError) and str(exc).startswith("output_")
            else "output_snapshot_failed"
        )
        return {
            "status": "blocked",
            "blockers": [code],
            "result": {"status": "blocked", "blockers": [code]},
        }


def _project_facade_gaussian_analyze(
    arguments: JsonDict,
    *,
    project_root: Path,
    task_id: str,
    workdir: Path,
    backend: str,
    execute_requested: bool,
) -> JsonDict:
    """Parse a local or collected Gaussian log without promoting scientific status."""

    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="analyze_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    arguments = normalized_arguments
    parser_name = optional_string(arguments.get("parser")) or "text_summary"
    parser_tool, parser_backend, parser_detail = gaussian_parse_tool_selection(parser_name)
    if parser_tool != "gaussian_parse_log_summary":
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["gaussian_log_parser_required"],
                "supported_parsers": ["text_summary"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    normalized_backend = str(backend or "local").strip().lower()
    execution_mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    read_only_remote_collection = execution_mode in {
        ExecutionMode.ASSIST,
        ExecutionMode.REPRODUCIBLE,
    }
    if normalized_backend == "local":
        log_path_value = optional_string(arguments.get("log_path"))
        if not log_path_value:
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="gaussian",
                workdir=workdir,
                backend=backend,
                delegated={
                    "status": "blocked",
                    "blockers": ["gaussian_log_path_required"],
                },
                execution_allowed=False,
                execute_requested=execute_requested,
            )
        log_path = Path(log_path_value).resolve(strict=False)
        if not log_path.is_file():
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="gaussian",
                workdir=workdir,
                backend=backend,
                delegated={
                    "status": "blocked",
                    "blockers": ["gaussian_log_missing"],
                },
                execution_allowed=False,
                execute_requested=execute_requested,
            )
        delegated = _project_facade_gaussian_parse_snapshot(
            log_path,
            parser_tool=parser_tool,
            max_bytes=arguments.get("max_bytes"),
        )
        if _project_facade_delegated_blocked(delegated):
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="gaussian",
                workdir=workdir,
                backend=backend,
                delegated=delegated,
                execution_allowed=False,
                execute_requested=execute_requested,
            )
        analysis_result, scientific_warnings = _project_facade_gaussian_analysis_result(
            delegated,
            parser_backend=parser_backend or "text_summary",
        )
        enriched = {
            **delegated,
            "result": {
                **_project_facade_result_payload(delegated),
                **analysis_result,
                "scientific_warnings": scientific_warnings,
            },
        }
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=enriched,
            execution_allowed=True,
            execute_requested=execute_requested,
            extra={
                "analysis_result": analysis_result,
                **delegated.get("output_binding", {}),
                "analysis_feedback": _project_facade_gaussian_analysis_feedback(
                    analysis_result,
                    scientific_warnings=scientific_warnings,
                ),
                "parser_backend": parser_detail or "text log summary",
            },
        )

    if normalized_backend not in {"remote", "gaussian", "gaussian-slurm", "gaussian_slurm"}:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["gaussian_remote_backend_required"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    remote_workdir = optional_string(arguments.get("remote_workdir"))
    log_name = optional_string(arguments.get("gaussian_log_name"))
    input_name = optional_string(arguments.get("input_file"))
    if not log_name and input_name:
        # Gaussian writes <input stem>.log next to the input; same rule as submit.
        log_name = PurePosixPath(input_name).stem + ".log"
    blockers = ["remote_workdir_required"] if not remote_workdir else []
    if not log_name:
        blockers.append("gaussian_log_name_required")
    elif (
        invalid_remote_artifact_pattern(log_name)
        or PurePosixPath(log_name).name != log_name
        or not log_name.lower().endswith((".log", ".out"))
    ):
        blockers.append("gaussian_log_name_invalid")
    if blockers:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": blockers},
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    local_dir_value = optional_string(arguments.get("local_dir")) or str(
        project_root / ".chem-compute" / "gaussian" / task_id
    )
    local_dir, local_dir_error = _project_facade_resolve_local_path(
        local_dir_value,
        project_root=project_root,
        field="local_dir",
    )
    if local_dir_error is not None or local_dir is None:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=local_dir_error or {"status": "blocked", "blockers": ["local_dir_invalid"]},
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    remote_paths = [remote_workdir]
    lease_block: JsonDict | None = None
    if not read_only_remote_collection:
        lease_block = _project_facade_remote_lease_block(
            arguments,
            project_root=project_root,
            engine="gaussian",
            operation="analyze",
            remote_paths=remote_paths,
        )
        if lease_block is not None:
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="gaussian",
                workdir=workdir,
                backend=backend,
                delegated=lease_block,
                execution_allowed=False,
                execute_requested=execute_requested,
            )

    collect_arguments: JsonDict = {
        "backend": normalized_backend,
        "target": optional_string(arguments.get("target")),
        "remote_workdir": remote_workdir,
        "local_dir": str(local_dir),
        "artifact_names": [log_name],
        "recursive": False,
        "timeout_seconds": arguments.get("timeout_seconds") or 600,
        "resources": dict(arguments.get("resources") or {}),
        "execute": execute_requested,
    }
    internal_authorization: JsonDict | None = None
    if (
        execute_requested
        and not read_only_remote_collection
        and not optional_string(arguments.get("authorization_ticket_path"))
    ):
        internal_authorization = issue_project_operation_ticket(
            arguments,
            action="remote_collect_gaussian_outputs",
            engine="gaussian",
            operation="analyze",
            target=optional_string(arguments.get("target")),
            remote_paths=remote_paths,
            expected_artifacts=[log_name],
            command_candidates=["remote_collect_gaussian_outputs", "gaussian_parse_log_summary"],
        )
        if internal_authorization.get("status") != "authorized":
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="gaussian",
                workdir=workdir,
                backend=backend,
                delegated={
                    "status": "blocked",
                    "blockers": list(
                        internal_authorization.get("blockers") or ["project_lease_required"]
                    ),
                    "authorization": internal_authorization,
                },
                execution_allowed=False,
                execute_requested=execute_requested,
                extra={"internal_authorization": internal_authorization},
            )
        collect_arguments["authorization_ticket_path"] = internal_authorization["ticket_path"]
    elif optional_string(arguments.get("authorization_ticket_path")):
        collect_arguments["authorization_ticket_path"] = arguments["authorization_ticket_path"]

    if not execute_requested:
        target_tool = (
            {
                "server": "remote-transfer",
                "tool": "remote_transfer_get",
                "arguments": {
                    "target": optional_string(arguments.get("target")),
                    "remote_path": posixpath.join(remote_workdir, log_name),
                    "local_path": str(local_dir / log_name),
                    "allowed_local_root": str(local_dir),
                },
            }
            if read_only_remote_collection
            else {
                "server": "remote-transfer",
                "tool": "remote_collect_gaussian_outputs",
                "arguments": collect_arguments,
            }
        )
        delegated = {
            "status": "planned",
            "call_status": "ok",
            "result_status": "planned",
            "result": {
                "status": "planned",
                "target_tool": target_tool,
                "collection_strategy": (
                    "per_file_remote_transfer"
                    if read_only_remote_collection
                    else "authorized_remote_archive"
                ),
            },
        }
        extra = (
            {"internal_authorization": internal_authorization} if internal_authorization else None
        )
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=delegated,
            execution_allowed=True,
            execute_requested=False,
            extra=extra,
        )

    collect_delegated = (
        _project_facade_collect_gaussian_read_only_log(
            arguments=arguments,
            project_root=project_root,
            local_dir=local_dir,
            remote_workdir=remote_workdir,
            log_name=log_name,
        )
        if read_only_remote_collection
        else lifecycle_delegate_tool(
            server="remote-transfer",
            tool="remote_collect_gaussian_outputs",
            arguments=collect_arguments,
        )
    )
    collection, collection_blockers = _project_facade_collect_gaussian_log(
        collect_delegated,
        project_root=project_root,
        local_dir=local_dir,
        log_name=log_name,
        remote_workdir=remote_workdir,
    )
    if collection_blockers:
        blocked = {
            **collect_delegated,
            "status": "blocked",
            "result_status": "blocked",
            "result": {
                **_project_facade_result_payload(collect_delegated),
                "status": "blocked",
                "blockers": collection_blockers,
            },
        }
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=blocked,
            execution_allowed=False,
            execute_requested=execute_requested,
            extra={
                "gaussian_collection": collection,
                **(
                    {"internal_authorization": internal_authorization}
                    if internal_authorization
                    else {}
                ),
            },
        )

    log_path = str(collection["artifacts"][0]["local_path"])
    parse_delegated = _project_facade_gaussian_parse_snapshot(
        Path(log_path),
        parser_tool=parser_tool,
        max_bytes=arguments.get("max_bytes"),
        collection=collection,
    )
    if _project_facade_delegated_blocked(parse_delegated):
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="gaussian",
            workdir=workdir,
            backend=backend,
            delegated=parse_delegated,
            execution_allowed=True,
            execute_requested=execute_requested,
            extra={
                "gaussian_collection": collection,
                **(
                    {"internal_authorization": internal_authorization}
                    if internal_authorization
                    else {}
                ),
            },
        )
    analysis_result, scientific_warnings = _project_facade_gaussian_analysis_result(
        parse_delegated,
        parser_backend=parser_backend or "text_summary",
    )
    enriched = {
        **parse_delegated,
        "side_effects_executed": True,
        "result": {
            **_project_facade_result_payload(parse_delegated),
            **analysis_result,
            "scientific_warnings": scientific_warnings,
        },
    }
    return _project_facade_projection(
        action="analyze",
        project_root=project_root,
        task_id=task_id,
        engine="gaussian",
        workdir=workdir,
        backend=backend,
        delegated=enriched,
        execution_allowed=True,
        execute_requested=execute_requested,
        extra={
            "gaussian_collection": collection,
            "analysis_result": analysis_result,
            **parse_delegated.get("output_binding", {}),
            "analysis_feedback": _project_facade_gaussian_analysis_feedback(
                analysis_result,
                scientific_warnings=scientific_warnings,
            ),
            "parser_backend": parser_detail or "text log summary",
            **(
                {"internal_authorization": internal_authorization} if internal_authorization else {}
            ),
        },
    )


def _project_facade_collect_gaussian_log(
    delegated: JsonDict,
    *,
    project_root: Path,
    local_dir: Path,
    log_name: str,
    remote_workdir: str,
) -> tuple[JsonDict, list[str]]:
    result = _project_facade_result_payload(delegated)
    blockers: list[str] = []
    result_blockers = result.get("blockers")
    if isinstance(result_blockers, list):
        blockers.extend(str(item) for item in result_blockers)
    if delegated.get("call_status") not in {None, "ok"}:
        blockers.append("gaussian_log_collection_failed")
    result_status = str(result.get("status") or delegated.get("result_status") or "").lower()
    if result_status in {"block", "blocked", "error", "failed"}:
        blockers.append("gaussian_log_collection_failed")
    artifacts = result.get("artifacts")
    if not isinstance(artifacts, list):
        manifest = result.get("artifact_manifest")
        artifacts = manifest.get("present") if isinstance(manifest, dict) else []
    collected: list[JsonDict] = []
    for item in artifacts if isinstance(artifacts, list) else []:
        if not isinstance(item, dict) or optional_string(item.get("name")) != log_name:
            continue
        raw_path = optional_string(item.get("local_path")) or optional_string(item.get("path"))
        if not raw_path:
            continue
        path = Path(raw_path).resolve(strict=False)
        if not path.is_relative_to(local_dir) or not path.is_relative_to(project_root):
            blockers.append("gaussian_log_outside_project")
            continue
        if not path.is_file():
            blockers.append("gaussian_log_missing_after_collection")
            continue
        local_sha256 = file_sha256(path)
        for field in ("sha256", "local_sha256"):
            declared = optional_string(item.get(field))
            if declared and declared.lower() != local_sha256.lower():
                blockers.append("gaussian_log_hash_mismatch")
        remote_sha256 = optional_string(item.get("remote_sha256"))
        if remote_sha256 and remote_sha256.lower() != local_sha256.lower():
            blockers.append("gaussian_log_hash_mismatch")
        collected.append(
            {
                "name": log_name,
                "local_path": str(path),
                "remote_path": posixpath.join(remote_workdir, log_name),
                "local_sha256": local_sha256,
                "remote_sha256": remote_sha256,
                "size": path.stat().st_size,
            }
        )
        break
    if not collected:
        blockers.append("gaussian_log_missing_after_collection")
    collection_status = "completed" if not blockers else "failed"
    return (
        {
            "collection_status": collection_status,
            "expected": [log_name],
            "missing": [] if collected else [log_name],
            "artifacts": collected,
            "local_dir": str(local_dir),
            "remote_workdir": remote_workdir,
            "hash_verification": "sha256",
        },
        sorted(set(blockers)),
    )


def _project_facade_collect_gaussian_read_only_log(
    *,
    arguments: JsonDict,
    project_root: Path,
    local_dir: Path,
    remote_workdir: str,
    log_name: str,
) -> JsonDict:
    """Read one declared Gaussian log without creating a remote archive."""

    target = optional_string(arguments.get("target"))
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    resolved_workdir_result = resolve_remote_transfer_source(
        target,
        remote_workdir,
        timeout_seconds=timeout_seconds,
        remote_root=optional_string(arguments.get("remote_root")),
        scan_descendants=False,
    )
    if resolved_workdir_result.get("status") != "completed" or not resolved_workdir_result.get(
        "path"
    ):
        return {
            "status": "blocked",
            "result": {
                "status": "blocked",
                "blockers": ["remote_workdir_resolution_failed"],
                "resolve_result": resolved_workdir_result,
            },
            "side_effects_executed": False,
            "mutating_side_effects_executed": False,
        }
    resolved_workdir = str(resolved_workdir_result["path"])
    local_dir.mkdir(parents=True, exist_ok=True)
    remote_path = posixpath.join(remote_workdir, log_name)
    resolved_result = resolve_remote_transfer_source(
        target,
        remote_path,
        timeout_seconds=timeout_seconds,
        remote_root=optional_string(arguments.get("remote_root")),
        scan_descendants=False,
    )
    blockers: list[str] = []
    transfer_results: list[JsonDict] = []
    artifacts: list[JsonDict] = []
    resolved_remote_path = optional_string(resolved_result.get("path"))
    if resolved_result.get("status") != "completed" or not resolved_remote_path:
        blockers.append(f"remote_artifact_resolution_failed:{log_name}")
    elif not remote_path_under(resolved_remote_path, resolved_workdir):
        blockers.append(f"remote_artifact_outside_workdir:{log_name}")
    elif is_remote_sensitive_content_name(resolved_remote_path):
        blockers.append(f"remote_sensitive_content_forbidden:{log_name}")
    local_path = (local_dir / log_name).resolve(strict=False)
    if not local_path.is_relative_to(local_dir) or not local_path.is_relative_to(project_root):
        blockers.append(f"gaussian_local_artifact_outside_project:{log_name}")
    elif local_path.exists():
        blockers.append(f"gaussian_local_artifact_exists:{log_name}")
    elif not blockers:
        transfer = remote_transfer_get(
            {
                "target": target,
                "remote_root": optional_string(arguments.get("remote_root")),
                "remote_path": resolved_remote_path,
                "local_path": str(local_path),
                "allowed_local_root": str(local_dir),
                "method": "scp",
                "create_parents": True,
                "timeout_seconds": timeout_seconds,
                **(
                    {"max_bytes": arguments["_observation_max_bytes"]}
                    if "_observation_max_bytes" in arguments
                    else {}
                ),
                "expected_outputs": [str(local_path)],
            }
        )
        transfer_results.append(transfer)
        transfer_status = str(transfer.get("status") or "").lower()
        if transfer_status not in {"completed", "ok"} or not local_path.is_file():
            blockers.append(f"gaussian_artifact_transfer_failed:{log_name}")
        else:
            checksum = remote_checksum(
                {
                    "location": "remote",
                    "remote_root": optional_string(arguments.get("remote_root")),
                    "target": target,
                    "path": resolved_remote_path,
                    "algorithm": "sha256",
                    "timeout_seconds": timeout_seconds,
                }
            )
            checksum_parts = str(checksum.get("stdout") or "").strip().split()
            remote_sha256 = checksum_parts[0].lower() if checksum_parts else None
            local_sha256 = file_sha256(local_path)
            if (
                checksum.get("status") not in {"completed", "ok"}
                or remote_sha256 is None
                or re.fullmatch(r"[0-9a-f]{64}", remote_sha256) is None
            ):
                blockers.append(f"gaussian_artifact_hash_read_failed:{log_name}")
            elif remote_sha256 != local_sha256.lower():
                blockers.append(f"gaussian_artifact_hash_mismatch:{log_name}")
            else:
                artifacts.append(
                    {
                        "name": log_name,
                        "path": str(local_path),
                        "local_sha256": local_sha256,
                        "remote_sha256": remote_sha256,
                        "transfer_status": transfer_status,
                    }
                )
    status = "collected" if not blockers and len(artifacts) == 1 else "blocked"
    return {
        "status": "ok" if status == "collected" else "blocked",
        "result": {
            "status": status,
            "backend": str(arguments.get("backend") or "remote").lower(),
            "remote_workdir": resolved_workdir,
            "local_dir": str(local_dir),
            "artifacts": artifacts,
            "blockers": sorted(set(blockers)),
            "transfers": transfer_results,
            "collection_strategy": "per_file_remote_transfer",
            "remote_archive_strategy": None,
        },
        "side_effects_executed": bool(transfer_results),
        "mutating_side_effects_executed": False,
    }


def _project_facade_gaussian_analysis_result(
    delegated: JsonDict,
    *,
    parser_backend: str,
) -> tuple[JsonDict, list[str]]:
    result = _project_facade_result_payload(delegated)
    parsed = result.get("parsed") if isinstance(result.get("parsed"), dict) else {}
    warnings: list[str] = []
    if not parsed:
        warnings.append("gaussian_parser_warning")
    if not parsed.get("normal_termination"):
        warnings.append("gaussian_normal_termination_missing")
    if parsed.get("error_termination"):
        warnings.append("gaussian_error_termination")
    failure_class = optional_string(parsed.get("failure_class"))
    if failure_class and failure_class != "none":
        warnings.append("gaussian_failure_marker")
    if int(parsed.get("imaginary_frequency_count") or 0) > 0:
        warnings.append("imaginary_frequencies")
    thermochemistry = parsed.get("thermochemistry")
    if parsed.get("thermochemistry_requested"):
        thermal_count = (
            sum(value is not None for value in thermochemistry.values())
            if isinstance(thermochemistry, dict)
            else 0
        )
        if thermal_count == 0:
            warnings.append("gaussian_thermochemistry_unavailable")
        elif thermal_count < 8:
            warnings.append("gaussian_thermochemistry_incomplete")
    route_metadata = parsed.get("route_metadata")
    if not isinstance(route_metadata, dict) or not optional_string(
        route_metadata.get("route_line")
    ):
        warnings.append("gaussian_route_metadata_missing")
    observations: list[str] = []
    if parsed.get("normal_termination"):
        observations.append("gaussian_normal_termination_observed")
    if parsed.get("last_scf_energy_hartree") is not None:
        observations.append("gaussian_scf_energy_observed")
    if parsed.get("frequencies_cm1"):
        observations.append(f"gaussian_frequency_count:{len(parsed['frequencies_cm1'])}")
    if isinstance(thermochemistry, dict) and any(
        value is not None for value in thermochemistry.values()
    ):
        observations.append("gaussian_thermochemistry_fields_observed")
    analysis_result = {
        **parsed,
        "parser_backend": parser_backend,
        "parser_status": str(result.get("status") or delegated.get("result_status") or "unknown"),
        "observations": observations,
        "scientific_warnings": sorted(set(warnings)),
    }
    return analysis_result, sorted(set(warnings))


def _project_facade_gaussian_analysis_feedback(
    analysis_result: JsonDict,
    *,
    scientific_warnings: list[str],
) -> JsonDict:
    normal = bool(analysis_result.get("normal_termination"))
    return {
        "status": "observed" if normal and not scientific_warnings else "review",
        "observations": list(analysis_result.get("observations") or []),
        "possible_explanation": (
            "Gaussian 日志显示了可解析的能量/频率或热化学观察; 这些观察仍取决于方法、参考态和收敛条件。"
            if normal
            else "Gaussian 日志未形成完整的正常终止证据, 当前只能作为不完整或失败运行的线索。"
        ),
        "experiment_correspondence": "可与实验能量、频率、热化学趋势或反应现象进行条件化对照。",
        "uncertainty": sorted(
            set(
                [
                    *scientific_warnings,
                    "method_basis_and_reference_state_not_independently_reviewed",
                    "parser_success_and_normal_termination_are_not_scientific_qualification",
                ]
            )
        ),
        "next_steps": [
            "核对方法、基组、荷电/自旋和 route",
            "检查 SCF/优化/频率收敛以及虚频是否符合任务目的",
            "需要文章或正式证据时再进入热化学参考态和结果资格流程",
        ],
        "parser_success_is_scientific_success": False,
        "normal_termination_is_scientific_success": False,
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def _project_facade_gromacs_plot_result(
    analysis_result: object, *, collection: JsonDict
) -> JsonDict:
    """Parse only verified collected XVG bytes; a bad binding yields no numeric data."""
    from chem_compute_core.contracts import ArtifactBundle, ArtifactReceipt
    from chem_compute_md.local_output import parse_md_artifacts
    from chem_compute_md.msd_fit import MsdFitParameters
    from output_identity import verified_output_snapshot

    result = dict(analysis_result) if isinstance(analysis_result, dict) else {}
    result.pop("sampling_diagnostics", None)
    result.pop("msd_fit_diagnostics", None)
    # Recompute diagnostics from verified bytes; never retain caller-supplied summaries.
    parser_parameters = dict(result.get("parser_parameters", {}))
    for key in ("msd_fit_diagnostics", "msd_fit_diagnostics_sha256"):
        parser_parameters.pop(key, None)
    result["parser_parameters"] = parser_parameters
    artifacts = [
        item
        for item in collection.get("artifacts", [])
        if isinstance(item, dict) and str(item.get("name", "")).endswith(".xvg")
    ]
    if collection.get("collection_status") != "completed" or len(artifacts) != 1:
        return {"output_binding_error": "output_collection_incomplete"}
    item = artifacts[0]
    try:
        path = Path(item["local_path"])
        with verified_output_snapshot([path], collection=collection) as snapshot:
            details = snapshot.identity[path.name]
            plot_data = None
            try:
                msd_fit = None
                if (
                    result.get("analysis_kind") == "msd"
                    and isinstance(result.get("msd_parameters"), dict)
                    and result["msd_parameters"].get("profile_id")
                    == GromacsMsdParameters.profile_id
                ):
                    msd = result["msd_parameters"]
                    method = GromacsMsdParameters.model_validate(
                        {key: msd[key] for key in GromacsMsdParameters.model_fields}
                    ).observation()
                    if method != msd:
                        raise ValueError("msd_method_observation_mismatch")
                    msd_fit = MsdFitParameters(
                        dimensions=method["dimensions"],
                        time_unit=method["time_unit"],
                        msd_unit=method["msd_unit"],
                        fit_start=method["msd_fit_start_ps"],
                        fit_end=method["msd_fit_end_ps"],
                    )
                parsed = parse_md_artifacts(
                    ArtifactBundle(
                        run_id="md.analysis.plot",
                        artifacts=[
                            ArtifactReceipt(
                                artifact_id="sha256:" + details["sha256"],
                                uri=str(snapshot.directory / path.name),
                                sha256=details["sha256"],
                                byte_size=details["bytes"],
                                media_type="text/plain",
                                role="analysis",
                            )
                        ],
                    ),
                    include_plot_data=True,
                    include_sampling_diagnostics=result.get("analysis_kind") == "energy",
                    msd_fit_parameters=msd_fit,
                )
                file_data = parsed.data["files"][0]
                plot_data = file_data["plot_data"]
                if (
                    result.get("analysis_kind") == "msd"
                    and result.get("msd_parameters", {}).get("profile_id")
                    == GromacsMsdParameters.profile_id
                ):
                    # The explicit msd method pins ps/nm^2; preserve raw XVG metadata too.
                    plot_data = {
                        **plot_data,
                        "x_axis_label": "时间间隔 (ps)",
                        "y_axis_label": "MSD (nm²)",
                        "series": [
                            {**series, "label": result["msd_parameters"]["analysis_selection"]}
                            for series in plot_data["series"]
                        ],
                    }
                if "sampling_diagnostics" in file_data:
                    diagnostic = file_data["sampling_diagnostics"]
                    result["sampling_diagnostics"] = diagnostic
                    result["parser_parameters"] = {
                        **result.get("parser_parameters", {}),
                        "sampling_diagnostics": {
                            key: diagnostic[key]
                            for key in ("profile_id", "parameters", "software_versions", "status")
                            if key in diagnostic
                        },
                        "sampling_diagnostics_sha256": hashlib.sha256(
                            json.dumps(diagnostic, sort_keys=True, allow_nan=False).encode()
                        ).hexdigest(),
                    }
                if "msd_fit_diagnostics" in file_data:
                    diagnostic = file_data["msd_fit_diagnostics"]
                    result["msd_fit_diagnostics"] = diagnostic
                    result["parser_parameters"].update(
                        msd_fit_diagnostics={
                            key: diagnostic[key]
                            for key in ("profile_id", "parameters", "software_versions", "status")
                            if key in diagnostic
                        },
                        msd_fit_diagnostics_sha256=hashlib.sha256(
                            json.dumps(diagnostic, sort_keys=True, allow_nan=False).encode()
                        ).hexdigest(),
                    )
            except (ValueError, KeyError):
                result.pop("plot_data", None)
                result["plot_warning"] = "曲线未更新: XVG 数据格式无法解析; 已回收的原文件保留"
                result["scientific_warnings"] = [
                    *result.get("scientific_warnings", []),
                    result["plot_warning"],
                ]
        result.update(
            output_identity=snapshot.identity,
            output_origin=snapshot.origin,
        )
        if plot_data is not None:
            result.update(plot_data=plot_data, parser_contract="chem.compute.md.xvg.v1")
    except (ValueError, OSError, KeyError) as exc:
        code = (
            str(exc)
            if isinstance(exc, ValueError) and str(exc).startswith("output_")
            else "output_parse_failed"
        )
        return {"output_binding_error": code}
    return result


def _project_facade_gromacs_analysis_feedback(
    analysis_result: object,
    *,
    collection_status: object,
    scientific_warnings: list[str],
) -> JsonDict:
    result = analysis_result if isinstance(analysis_result, dict) else {}
    completed = collection_status == "completed"
    return {
        "status": "observed" if completed else "review",
        "observations": list(result.get("observations") or []),
        "possible_explanation": result.get("scientific_interpretation")
        or "GROMACS 分析表提供了条件化观察, 不能单独证明科学结论。",
        "experiment_correspondence": "可与实验能量、扩散或时间趋势进行定性对照。",
        "uncertainty": sorted(
            set(
                [
                    *scientific_warnings,
                    "analysis_window_and_selection_not_independently_reviewed",
                    "statistical_convergence_not_evaluated",
                ]
            )
        ),
        "next_steps": [
            "检查单位、PBC 和选择项",
            "评估采样窗口、自相关和重复轨迹",
            "需要文章或正式证据时再进入统计资格流程",
        ],
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def has_any_lifecycle_evidence(arguments: JsonDict, gate_args: JsonDict, keys: list[str]) -> bool:
    for key in keys:
        if arguments.get(key) not in (None, "", [], {}):
            return True
        if gate_args.get(key) not in (None, "", [], {}):
            return True
    return False


def merge_lifecycle_arguments(base: JsonDict, extra: object, passthrough: list[str]) -> JsonDict:
    merged = {key: base[key] for key in passthrough if key in base and base[key] is not None}
    if isinstance(extra, dict):
        merged.update(extra)
    return merged


def lifecycle_skip(reason: str, *, server: str, tool: str | None = None) -> JsonDict:
    return {
        "status": "SKIP",
        "reason": reason,
        "server": server,
        "tool": tool,
        "result": {},
    }


def lifecycle_status_call_has_evidence(call: JsonDict) -> bool:
    if call.get("status") == "SKIP":
        return False
    if call.get("call_status") != "ok":
        return False
    result = call.get("result")
    if not isinstance(result, dict):
        return False
    return result.get("status") in {"ok", "partial_ok"}


def lifecycle_status_call_failure_blockers(call: JsonDict, *, role: str) -> list[str]:
    if call.get("status") == "SKIP":
        return []
    result = call.get("result") if isinstance(call.get("result"), dict) else {}
    result_status = str(call.get("result_status") or result.get("status") or "").lower()
    failed = call.get("call_status") not in {None, "ok"} or result_status in {
        "block",
        "blocked",
        "error",
        "failed",
        "rejected",
    }
    if not failed:
        return []
    blockers = [f"{role}_tool_failed"]
    error = call.get("error") if isinstance(call.get("error"), dict) else {}
    error_code = str(error.get("code") or "")
    if error_code:
        blockers.append(f"{role}_tool_{error_code}")
    if error_code == "handler_exception":
        blockers.append("target_tool_exception")
    result_blockers = result.get("blockers")
    if isinstance(result_blockers, list):
        blockers.extend(str(blocker) for blocker in result_blockers)
    return list(dict.fromkeys(blockers))


def lifecycle_monitoring_evidence_summary(*, scheduler: JsonDict, progress: JsonDict) -> JsonDict:
    scheduler_has_evidence = lifecycle_status_call_has_evidence(scheduler)
    progress_has_evidence = lifecycle_status_call_has_evidence(progress)
    failure_blockers = [
        *lifecycle_status_call_failure_blockers(scheduler, role="scheduler"),
        *lifecycle_status_call_failure_blockers(progress, role="engine_progress"),
    ]
    blockers: list[str] = []
    if not scheduler_has_evidence:
        blockers.append("scheduler_evidence_missing")
    if not progress_has_evidence:
        blockers.append("engine_progress_evidence_missing")
    blockers = list(dict.fromkeys([*blockers, *failure_blockers]))
    if failure_blockers or (not scheduler_has_evidence and not progress_has_evidence):
        status = "BLOCK"
        monitoring_status = "BLOCK"
    elif blockers:
        status = "REVIEW"
        monitoring_status = "REVIEW"
    else:
        status = "ok"
        monitoring_status = "PASS"
    return {
        "status": status,
        "monitoring_evidence_status": monitoring_status,
        "status_evidence_complete": not blockers,
        "status_evidence_blockers": blockers,
        "scheduler_evidence_observed": scheduler_has_evidence,
        "engine_progress_evidence_observed": progress_has_evidence,
        "status_evidence_required": [
            "scheduler evidence",
            "engine progress or bounded log/file evidence",
        ],
    }


_LIFECYCLE_PROTECTED_CONTEXT_FIELDS = frozenset(
    {
        "engine",
        "project_root",
        "workdir",
        "manifest_path",
        "input_file",
        "structure_path",
        "campaign_root",
        "remote_workdir",
        "local_dir",
        "backend",
        "target",
        "task_family",
        "logical_task_id",
        "task_id",
        "request_id",
        "submission_locator",
        "submission_ref",
        "expected_remote_hashes",
        "remote_input_sources",
        "project_lease_path",
        "lease_id",
        "authorization_ticket",
        "authorization_ticket_path",
        "execute",
    }
)


def lifecycle_filtered_target_arguments(
    *,
    server: str,
    tool: str,
    arguments: JsonDict,
    nested_key: str | None = None,
    forced: JsonDict | None = None,
) -> JsonDict:
    spec = build_tools(server).get(tool)
    if spec is None:
        return {}
    properties = spec.input_schema.get("properties") or {}
    target_args = {
        key: arguments[key] for key in properties if key in arguments and arguments[key] is not None
    }
    for key in ["target_arguments", nested_key]:
        nested = arguments.get(key) if key else None
        if isinstance(nested, dict):
            target_args.update(
                {
                    child_key: child_value
                    for child_key, child_value in nested.items()
                    if child_key in properties
                    and child_value is not None
                    and (
                        child_key not in _LIFECYCLE_PROTECTED_CONTEXT_FIELDS
                        or child_key not in target_args
                    )
                }
            )
    if forced:
        target_args.update({key: value for key, value in forced.items() if value is not None})
    return target_args


def lifecycle_required_fields_missing(*, server: str, tool: str, arguments: JsonDict) -> list[str]:
    spec = build_tools(server).get(tool)
    if spec is None:
        return ["target_tool_not_registered"]
    return [
        field
        for field in spec.input_schema.get("required") or []
        if not optional_string(arguments.get(field))
    ]


def real_run_preflight_target(engine: str, arguments: JsonDict) -> tuple[str, str, JsonDict]:
    if engine == "vasp":
        server = "vasp"
        tool = "preflight_vasp_submission_strategy"
        target_args = lifecycle_filtered_target_arguments(
            server=server,
            tool=tool,
            arguments=arguments,
            nested_key="preflight_arguments",
        )
    elif engine == "gaussian":
        server = "gaussian"
        tool = "gaussian_submit_ready_task"
        target_args = lifecycle_filtered_target_arguments(
            server=server,
            tool=tool,
            arguments=arguments,
            nested_key="preflight_arguments",
            forced={"dry_run": True},
        )
    else:
        return "", "", {}
    return server, tool, target_args


def real_run_submit_target(engine: str, arguments: JsonDict) -> tuple[str, str, JsonDict]:
    if engine == "vasp":
        server = "vasp"
        tool = "submit_canonical_vasp_task"
    elif engine == "gaussian":
        server = "remote-cluster"
        tool = "remote_submit_canonical_gaussian_task"
    else:
        return "", "", {}
    return (
        server,
        tool,
        lifecycle_filtered_target_arguments(
            server=server,
            tool=tool,
            arguments=arguments,
            nested_key="submit_arguments",
        ),
    )


def lifecycle_preflight_requires_remote_authorization(
    *, engine: str, arguments: JsonDict, target_args: JsonDict
) -> bool:
    backend = str(target_args.get("backend") or arguments.get("backend") or "remote").lower()
    if backend == "local":
        return False
    if engine == "vasp":
        return target_args.get("fixture_sinfo_stdout") is None
    if engine == "gaussian":
        return arguments.get("include_remote_environment", True) is not False
    return False


def gaussian_remote_environment_target_arguments(arguments: JsonDict) -> tuple[JsonDict, JsonDict]:
    base = {
        key: arguments[key]
        for key in ["target", "module", "utilities", "scratch_path", "timeout_seconds"]
        if key in arguments and arguments[key] is not None
    }
    nested = arguments.get("remote_environment_arguments")
    if isinstance(nested, dict):
        base.update({key: value for key, value in nested.items() if value is not None})
    module_args = {
        key: base[key]
        for key in ["target", "module", "utilities", "timeout_seconds"]
        if key in base and base[key] is not None
    }
    scratch_args = {
        key: base[key]
        for key in ["target", "scratch_path", "timeout_seconds"]
        if key in base and base[key] is not None
    }
    module_nested = arguments.get("module_probe_arguments")
    if isinstance(module_nested, dict):
        module_args.update(
            {key: value for key, value in module_nested.items() if value is not None}
        )
    scratch_nested = arguments.get("scratch_check_arguments")
    if isinstance(scratch_nested, dict):
        scratch_args.update(
            {key: value for key, value in scratch_nested.items() if value is not None}
        )
    return module_args, scratch_args


def lifecycle_gaussian_remote_environment(
    arguments: JsonDict,
) -> tuple[JsonDict, JsonDict, JsonDict]:
    module_args, scratch_args = gaussian_remote_environment_target_arguments(arguments)
    module_probe = lifecycle_delegate_tool(
        server="remote-cluster",
        tool="remote_gaussian_module_probe",
        arguments=module_args,
    )
    scratch_check = lifecycle_delegate_tool(
        server="remote-cluster",
        tool="remote_gaussian_scratch_check",
        arguments=scratch_args,
    )
    module_result = (
        module_probe.get("result") if isinstance(module_probe.get("result"), dict) else {}
    )
    scratch_result = (
        scratch_check.get("result") if isinstance(scratch_check.get("result"), dict) else {}
    )
    blockers = []
    module_probe_ok = gaussian_lifecycle_probe_is_valid(module_result)
    if lifecycle_target_result_is_blocking(
        call_status=module_probe.get("call_status"),
        result_status=module_result.get("status"),
    ) or not module_probe_ok:
        blockers.append("gaussian_module_probe_failed")
    if lifecycle_target_result_is_blocking(
        call_status=scratch_check.get("call_status"),
        result_status=scratch_result.get("status"),
    ):
        blockers.append("gaussian_scratch_check_failed")
    return (
        module_probe,
        scratch_check,
        {
            "remote_environment_status": "BLOCK" if blockers else "PASS",
            "remote_environment_blockers": blockers,
            "remote_preflight_read_executed": not blockers,
            "scientific_gate_status": "unknown",
        },
    )


def gaussian_lifecycle_probe_is_valid(result: JsonDict) -> bool:
    utilities = result.get("utilities")
    available = result.get("available_utilities")
    if not isinstance(utilities, list) or not utilities or not isinstance(available, dict):
        return False
    return (
        result.get("status") == "ok"
        and result.get("probe_status") == "probe_ok"
        and result.get("module_load_status") == "loaded"
        and not result.get("missing_utilities")
        and all(optional_string(available.get(str(tool))) for tool in utilities)
        and result.get("scientific_gate_status") == "unknown"
        and result.get("publication_ready") is False
        and result.get("can_promote_to_success") is False
        and result.get("can_promote_to_claim_evidence") is False
    )


def lifecycle_preflight_authorization_block(
    *, engine: str, arguments: JsonDict, target_tool: JsonDict, submit_target_tool: JsonDict
) -> JsonDict | None:
    ticket_path_value = optional_string(arguments.get("authorization_ticket_path"))
    if ticket_path_value:
        ticket_path = Path(ticket_path_value).expanduser()
        if not ticket_path.exists() or not ticket_path.is_file():
            return lifecycle_planned_response(
                engine=engine,
                action="preflight",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "submit_target_tool": submit_target_tool,
                    "blockers": ["authorization_ticket_path_missing"],
                    "authorization_ticket_path": str(ticket_path),
                    "authorization_required": True,
                    "preflight_execution_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "remote_preflight_read_executed": False,
                    "preflight_is_submit_authorization": False,
                    "final_input_approval_performed": False,
                    "claim_release_performed": False,
                },
            )
        authorization = validate_remote_authorization(arguments, action=f"{engine}_preflight_read")
        if authorization.get("status") != "authorized":
            return lifecycle_planned_response(
                engine=engine,
                action="preflight",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "submit_target_tool": submit_target_tool,
                    "blockers": ["authorization_ticket_scope_invalid"],
                    "authorization": authorization,
                    "authorization_required": True,
                    "preflight_execution_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "remote_preflight_read_executed": False,
                    "preflight_is_submit_authorization": False,
                    "final_input_approval_performed": False,
                    "claim_release_performed": False,
                },
            )
    # Remote preflight only reads the requested workdir and environment.  It
    # is deliberately usable without a hand-written execution ticket so an
    # agent can discover what is missing before asking the user to authorize a
    # write or scheduler submission.  An explicitly supplied ticket is still
    # checked above, and the delegated domain tool keeps its own path policy.
    return None


def chem_compute_real_run_preflight(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    if engine not in {"vasp", "gaussian"}:
        return lifecycle_planned_response(
            engine=engine,
            action="preflight",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )
    server, tool, target_args = real_run_preflight_target(engine, arguments)
    submit_server, submit_tool, submit_args = real_run_submit_target(engine, arguments)
    target_tool = lifecycle_target_tool(server, tool, target_args)
    submit_target_tool = lifecycle_target_tool(submit_server, submit_tool, submit_args)
    missing = lifecycle_required_fields_missing(server=server, tool=tool, arguments=target_args)
    if missing:
        return lifecycle_planned_response(
            engine=engine,
            action="preflight",
            target_tool=target_tool,
            status="BLOCK",
            extra={
                "blockers": ["preflight_required_fields_missing"],
                "missing_fields": missing,
                "submit_target_tool": submit_target_tool,
                "preflight_is_submit_authorization": False,
                "final_input_approval_performed": False,
            },
        )
    if arguments.get("execute") is not True:
        return lifecycle_planned_response(
            engine=engine,
            action="preflight",
            target_tool=target_tool,
            extra={
                "preflight_execution_required": True,
                "submit_target_tool": submit_target_tool,
                "preflight_is_submit_authorization": False,
                "final_input_approval_performed": False,
            },
        )
    if lifecycle_preflight_requires_remote_authorization(
        engine=engine, arguments=arguments, target_args=target_args
    ):
        authorization_block = lifecycle_preflight_authorization_block(
            engine=engine,
            arguments=arguments,
            target_tool=target_tool,
            submit_target_tool=submit_target_tool,
        )
        if authorization_block is not None:
            return authorization_block
    delegated = lifecycle_delegate_tool(server=server, tool=tool, arguments=target_args)
    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    target_result_status = result.get("status")
    blocked = lifecycle_target_result_is_blocking(
        call_status=delegated.get("call_status"),
        result_status=target_result_status,
    )
    extra: JsonDict = {}
    if (
        engine == "gaussian"
        and arguments.get("include_remote_environment", True) is not False
        and not blocked
    ):
        module_probe, scratch_check, remote_environment = lifecycle_gaussian_remote_environment(
            arguments
        )
        extra.update(
            {
                "module_probe": module_probe,
                "scratch_check": scratch_check,
                **remote_environment,
            }
        )
        blocked = remote_environment["remote_environment_status"] == "BLOCK"
    return {
        "status": "BLOCK" if blocked else "ok",
        "schema_version": "chem_compute_real_run_preflight.v1",
        "engine": engine,
        "action": "preflight",
        "target_tool": target_tool,
        "submit_target_tool": submit_target_tool,
        "result": delegated.get("result"),
        "target_call_status": delegated.get("call_status"),
        "target_result_status": target_result_status,
        "side_effects_executed": False,
        "mutating_side_effects_executed": False,
        "preflight_is_submit_authorization": False,
        "final_input_approval_performed": False,
        **lifecycle_boundary_fields(),
        **extra,
    }


def chem_compute_real_run_submit(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    if engine not in {"vasp", "gaussian"}:
        return lifecycle_planned_response(
            engine=engine,
            action="submit",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )
    server, tool, target_args = real_run_submit_target(engine, arguments)
    target_tool = lifecycle_target_tool(server, tool, target_args)
    internal_ticket: JsonDict | None = None
    if (
        engine == "gaussian"
        and str(arguments.get("backend") or "remote").lower() != "local"
        and arguments.get("execute") is True
        and not optional_string(target_args.get("authorization_ticket_path"))
        and optional_string(arguments.get("project_root"))
    ):
        internal_ticket = issue_project_operation_ticket(
            arguments,
            action="submit_canonical_slurm",
            engine=engine,
            operation="submit",
            target=optional_string(arguments.get("target")),
            remote_paths=[
                str(value)
                for value in [
                    target_args.get("remote_workdir"),
                    target_args.get("workdir"),
                    target_args.get("submission_locator"),
                ]
                if optional_string(value)
            ],
        )
        if internal_ticket.get("status") == "authorized":
            target_args["authorization_ticket_path"] = internal_ticket["ticket_path"]
            target_tool = lifecycle_target_tool(server, tool, target_args)
        else:
            return lifecycle_planned_response(
                engine=engine,
                action="submit",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "blockers": list(internal_ticket.get("blockers") or ["project_lease_required"]),
                    "authorization": internal_ticket,
                    "authorization_required": True,
                    "scheduler_submit_executed": False,
                    "final_input_approval_performed": False,
                },
            )
    missing = lifecycle_required_fields_missing(server=server, tool=tool, arguments=target_args)
    if missing:
        return lifecycle_planned_response(
            engine=engine,
            action="submit",
            target_tool=target_tool,
            status="BLOCK",
            extra={
                "blockers": ["submit_required_fields_missing"],
                "missing_fields": missing,
                "authorization_required": True,
                "scheduler_submit_executed": False,
                "final_input_approval_performed": False,
            },
        )
    if arguments.get("execute") is not True:
        return lifecycle_planned_response(
            engine=engine,
            action="submit",
            target_tool=target_tool,
            extra={
                "submit_execution_required": True,
                "authorization_required": True,
                "scheduler_submit_planned": True,
                "scheduler_submit_executed": False,
                "final_input_approval_performed": False,
            },
        )
    if engine != "vasp":
        ticket_path_value = optional_string(target_args.get("authorization_ticket_path"))
        if ticket_path_value and not Path(ticket_path_value).expanduser().is_file():
            return lifecycle_planned_response(
                engine=engine,
                action="submit",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "blockers": ["authorization_ticket_path_missing"],
                    "authorization_ticket_path": str(Path(ticket_path_value).expanduser()),
                    "authorization_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "scheduler_submit_executed": False,
                    "final_input_approval_performed": False,
                },
            )
        authorization_action = (
            "submit_canonical_slurm" if engine == "gaussian" else f"{engine}_submit"
        )
        authorization = validate_remote_authorization(target_args, action=authorization_action)
        if authorization.get("status") != "authorized":
            return lifecycle_planned_response(
                engine=engine,
                action="submit",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "blockers": list(
                        authorization.get("blockers") or ["authorization_ticket_required"]
                    ),
                    "authorization": authorization,
                    "authorization_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "scheduler_submit_executed": False,
                    "final_input_approval_performed": False,
                    "claim_release_performed": False,
                },
            )
    delegated = lifecycle_delegate_tool(server=server, tool=tool, arguments=target_args)
    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    target_result_status = str(result.get("status") or "")
    if engine == "vasp":
        scheduler_submitted = bool(result.get("submission_performed"))
        scheduler_submit_attempted = bool(result.get("submission_attempted") or scheduler_submitted)
        submission_result_unknown = target_result_status.lower() == "submission_result_unknown"
    else:
        scheduler_submitted = target_result_status.lower() == "submitted"
        scheduler_submit_attempted = scheduler_submitted
        submission_result_unknown = False
    blocked = lifecycle_target_result_is_blocking(
        call_status=delegated.get("call_status"),
        result_status=target_result_status,
    )
    response_status = (
        "submitted"
        if scheduler_submitted and target_result_status.lower() == "evidence_recorded"
        else "BLOCK"
        if blocked
        else "REVIEW"
    )
    return {
        "status": response_status,
        "schema_version": "chem_compute_real_run_submit.v1",
        "engine": engine,
        "action": "submit",
        "target_tool": target_tool,
        "result": delegated.get("result"),
        "target_call_status": delegated.get("call_status"),
        "target_result_status": result.get("status"),
        "side_effects_executed": scheduler_submit_attempted,
        "mutating_side_effects_executed": scheduler_submit_attempted,
        "scheduler_submit_attempted": scheduler_submit_attempted,
        "scheduler_submit_executed": scheduler_submit_attempted,
        "scheduler_submission_confirmed": scheduler_submitted,
        "scheduler_submit_outcome_known": not submission_result_unknown,
        "resubmission_permitted": result.get("resubmission_permitted"),
        "authorization_preserved": True,
        **({"internal_authorization": internal_ticket} if internal_ticket else {}),
        "final_input_approval_performed": False,
        "claim_release_performed": False,
        **lifecycle_boundary_fields(),
    }


def lifecycle_status_call_requires_remote_authorization(
    *,
    tool: str,
    arguments: JsonDict,
) -> bool:
    if arguments.get("fixture_stdout") is not None:
        return False
    if str(arguments.get("backend") or "remote").lower() == "local":
        return False
    return tool in {
        "remote_job_detail",
        "remote_vasp_progress",
        "remote_vasp_monitor_snapshot",
        "remote_gaussian_status",
        "remote_gaussian_progress",
    }


def lifecycle_status_authorization_block(
    *,
    engine: str,
    arguments: JsonDict,
    scheduler_target_tool: JsonDict,
    progress_target_tool: JsonDict,
) -> JsonDict | None:
    ticket_path_value = optional_string(arguments.get("authorization_ticket_path"))
    if ticket_path_value:
        ticket_path = Path(ticket_path_value).expanduser()
        if not ticket_path.exists() or not ticket_path.is_file():
            return lifecycle_planned_response(
                engine=engine,
                action="status",
                target_tool=scheduler_target_tool,
                status="BLOCK",
                extra={
                    "progress_target_tool": progress_target_tool,
                    "blockers": ["authorization_ticket_path_missing"],
                    "authorization_ticket_path": str(ticket_path),
                    "authorization_required": True,
                    "status_execution_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "remote_status_read_executed": False,
                    "claim_release_performed": False,
                },
            )
        authorization = validate_remote_authorization(arguments, action=f"{engine}_status_read")
        if authorization.get("status") != "authorized":
            return lifecycle_planned_response(
                engine=engine,
                action="status",
                target_tool=scheduler_target_tool,
                status="BLOCK",
                extra={
                    "progress_target_tool": progress_target_tool,
                    "blockers": ["authorization_ticket_scope_invalid"],
                    "authorization": authorization,
                    "authorization_required": True,
                    "status_execution_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "remote_status_read_executed": False,
                    "claim_release_performed": False,
                },
            )
    # Scheduler/progress status is read-only.  Keep malformed explicit ticket
    # paths blocked, but do not make agents manufacture a ticket merely to
    # inspect a job or bounded engine progress.
    return None


def lifecycle_vasp_snapshot_projection_call(
    snapshot_call: JsonDict,
    *,
    tool: str,
    result: JsonDict | None,
) -> JsonDict:
    return {
        "server": "remote-cluster",
        "tool": tool,
        "requested_tool": tool,
        "canonical_tool": tool,
        "projection_source_tool": "remote_vasp_monitor_snapshot",
        "call_status": snapshot_call.get("call_status"),
        "result_status": result.get("status")
        if isinstance(result, dict)
        else snapshot_call.get("result_status"),
        "error": snapshot_call.get("error"),
        "result": result,
    }


def lifecycle_vasp_scheduler_projection(
    snapshot_call: JsonDict,
    *,
    enabled: bool,
    job_ids: list[str],
) -> JsonDict:
    if not enabled or not job_ids:
        return lifecycle_skip(
            "job_ids_missing_or_scheduler_disabled",
            server="remote-cluster",
            tool="remote_job_detail",
        )
    snapshot = snapshot_call.get("result")
    if snapshot_call.get("call_status") != "ok" or not isinstance(snapshot, dict):
        return lifecycle_vasp_snapshot_projection_call(
            snapshot_call,
            tool="remote_job_detail",
            result=None,
        )
    job_observations = snapshot.get("jobs") if isinstance(snapshot.get("jobs"), dict) else {}
    lookup = (
        job_observations.get("lookup_by_job")
        if isinstance(job_observations.get("lookup_by_job"), dict)
        else {}
    )
    errors = (
        job_observations.get("errors_by_job")
        if isinstance(job_observations.get("errors_by_job"), dict)
        else {}
    )
    jobs = [lookup[job_id] for job_id in job_ids if isinstance(lookup.get(job_id), dict)]
    found = [job_id for job_id in job_ids if isinstance(lookup.get(job_id), dict)]
    missing = [job_id for job_id in job_ids if job_id not in set(found)]
    snapshot_status = str(snapshot.get("status") or "").lower()
    status = (
        "failed"
        if snapshot_status in {"failed", "blocked"}
        else "partial_ok"
        if snapshot_status == "partial" or errors
        else "ok"
    )
    return lifecycle_vasp_snapshot_projection_call(
        snapshot_call,
        tool="remote_job_detail",
        result={
            "status": status,
            "snapshot_id": snapshot.get("snapshot_id"),
            "target": snapshot.get("target"),
            "job_ids": job_ids,
            "found_job_ids": found,
            "missing_job_ids": missing,
            "lookup_by_job": lookup,
            "errors_by_job": errors,
            "accounting_by_job": job_observations.get("accounting_by_job") or {},
            "jobs": jobs,
            "execution": snapshot.get("transport_receipt"),
            "can_promote_to_success": False,
        },
    )


def lifecycle_vasp_progress_projection(
    snapshot_call: JsonDict,
    *,
    enabled: bool,
    workdirs: list[str],
) -> JsonDict:
    if not enabled or not workdirs:
        return lifecycle_skip(
            "workdirs_missing_or_progress_disabled",
            server="remote-cluster",
            tool="remote_vasp_progress",
        )
    snapshot = snapshot_call.get("result")
    if snapshot_call.get("call_status") != "ok" or not isinstance(snapshot, dict):
        return lifecycle_vasp_snapshot_projection_call(
            snapshot_call,
            tool="remote_vasp_progress",
            result=None,
        )
    tasks = snapshot.get("progress") if isinstance(snapshot.get("progress"), list) else []
    snapshot_status = str(snapshot.get("status") or "").lower()
    status = (
        "failed"
        if snapshot_status in {"failed", "blocked"}
        else "partial_ok"
        if snapshot_status == "partial"
        else "ok"
    )
    return lifecycle_vasp_snapshot_projection_call(
        snapshot_call,
        tool="remote_vasp_progress",
        result={
            "status": status,
            "snapshot_id": snapshot.get("snapshot_id"),
            "backend": "remote",
            "target": snapshot.get("target"),
            "tasks": tasks,
            "execution": snapshot.get("transport_receipt"),
            "can_promote_to_success": False,
        },
    )


def chem_compute_real_run_status(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    target = optional_string(arguments.get("target"))
    job_ids = [str(job_id) for job_id in arguments.get("job_ids") or []]
    workdirs = [str(path) for path in arguments.get("workdirs") or []]
    if not workdirs and optional_string(arguments.get("workdir")):
        workdirs = [str(arguments["workdir"])]
    include_scheduler = arguments.get("include_scheduler", True) is not False
    include_progress = arguments.get("include_progress", True) is not False
    if engine not in {"vasp", "gaussian"}:
        return lifecycle_planned_response(
            engine=engine,
            action="status",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )

    execute = arguments.get("execute") is not False
    scheduler: JsonDict
    progress: JsonDict
    monitor_snapshot: JsonDict | None = None
    if engine == "vasp":
        scheduler_args = merge_lifecycle_arguments(
            {"target": target, "job_ids": job_ids},
            arguments.get("scheduler_arguments"),
            ["target", "job_ids"],
        )
        progress_args = merge_lifecycle_arguments(
            {"target": target, "workdirs": workdirs},
            arguments.get("progress_arguments"),
            ["target", "workdirs"],
        )
        snapshot_args = {
            "job_ids": job_ids if include_scheduler else [],
            "workdirs": workdirs if include_progress else [],
        }
        if optional_string(arguments.get("remote_root")):
            snapshot_args["remote_root"] = optional_string(arguments.get("remote_root"))
        if optional_string(arguments.get("queue_workdir_prefix")):
            snapshot_args["queue_workdir_prefix"] = optional_string(
                arguments.get("queue_workdir_prefix")
            )
        if target is not None:
            snapshot_args["target"] = target
        for key in ("target", "job_ids", "timeout_seconds"):
            if key in scheduler_args and key != "fixture_stdout":
                snapshot_args[key] = scheduler_args[key]
        for key in (
            "target",
            "workdirs",
            "lines",
            "timeout_seconds",
            "queue_workdir_prefix",
        ):
            if key in progress_args and key != "fixture_stdout":
                snapshot_args[key] = progress_args[key]
        if isinstance(arguments.get("snapshot_arguments"), dict):
            snapshot_args.update(arguments["snapshot_arguments"])
        if not include_scheduler:
            snapshot_args["job_ids"] = []
        if not include_progress:
            snapshot_args["workdirs"] = []
        snapshot_target_tool = lifecycle_target_tool(
            "remote-cluster",
            "remote_vasp_monitor_snapshot",
            snapshot_args,
        )
        scheduler_target_tool = lifecycle_target_tool(
            "remote-cluster", "remote_job_detail", scheduler_args
        )
        progress_target_tool = lifecycle_target_tool(
            "remote-cluster", "remote_vasp_progress", progress_args
        )
        if not execute:
            return lifecycle_planned_response(
                engine=engine,
                action="status",
                target_tool=snapshot_target_tool,
                extra={
                    "scheduler_target_tool": scheduler_target_tool,
                    "progress_target_tool": progress_target_tool,
                    "status_execution_required": True,
                },
            )
        if (
            scheduler_args.get("fixture_stdout") is not None
            or progress_args.get("fixture_stdout") is not None
        ) and snapshot_args.get("fixture_stdout") is None:
            return lifecycle_planned_response(
                engine=engine,
                action="status",
                target_tool=snapshot_target_tool,
                status="BLOCK",
                extra={
                    "scheduler_target_tool": scheduler_target_tool,
                    "progress_target_tool": progress_target_tool,
                    "blockers": ["legacy_vasp_fixture_requires_framed_snapshot_fixture"],
                    "remote_status_read_executed": False,
                },
            )
        snapshot_requested = bool(
            (include_scheduler and snapshot_args.get("job_ids"))
            or (include_progress and snapshot_args.get("workdirs"))
            or snapshot_args.get("fixture_stdout") is not None
        )
        status_remote_read_required = snapshot_requested and (
            lifecycle_status_call_requires_remote_authorization(
                tool="remote_vasp_monitor_snapshot",
                arguments=snapshot_args,
            )
        )
        if status_remote_read_required:
            authorization_block = lifecycle_status_authorization_block(
                engine=engine,
                arguments=arguments,
                scheduler_target_tool=snapshot_target_tool,
                progress_target_tool=progress_target_tool,
            )
            if authorization_block is not None:
                return authorization_block
        monitor_snapshot = (
            lifecycle_delegate_tool(
                server="remote-cluster",
                tool="remote_vasp_monitor_snapshot",
                arguments=snapshot_args,
            )
            if snapshot_requested
            else lifecycle_skip(
                "job_ids_and_workdirs_missing_or_monitoring_disabled",
                server="remote-cluster",
                tool="remote_vasp_monitor_snapshot",
            )
        )
        scheduler = lifecycle_vasp_scheduler_projection(
            monitor_snapshot,
            enabled=include_scheduler,
            job_ids=job_ids,
        )
        progress = lifecycle_vasp_progress_projection(
            monitor_snapshot,
            enabled=include_progress,
            workdirs=workdirs,
        )
    else:
        scheduler_args = merge_lifecycle_arguments(
            {"target": target, "job_ids": job_ids, "include_sacct": True},
            arguments.get("scheduler_arguments"),
            ["target", "job_ids", "include_sacct"],
        )
        progress_args = merge_lifecycle_arguments(
            {"target": target, "job_ids": job_ids},
            arguments.get("progress_arguments"),
            ["target", "job_ids"],
        )
        scheduler_target_tool = lifecycle_target_tool(
            "remote-cluster", "remote_gaussian_status", scheduler_args
        )
        progress_target_tool = lifecycle_target_tool(
            "gaussian", "remote_gaussian_progress", progress_args
        )
        if not execute:
            return lifecycle_planned_response(
                engine=engine,
                action="status",
                target_tool=scheduler_target_tool,
                extra={
                    "progress_target_tool": progress_target_tool,
                    "status_execution_required": True,
                },
            )
        status_remote_read_required = (
            include_scheduler
            and bool(job_ids or scheduler_args.get("fixture_stdout"))
            and lifecycle_status_call_requires_remote_authorization(
                tool="remote_gaussian_status", arguments=scheduler_args
            )
        ) or (
            include_progress
            and bool(progress_args.get("job_ids"))
            and lifecycle_status_call_requires_remote_authorization(
                tool="remote_gaussian_progress", arguments=progress_args
            )
        )
        if status_remote_read_required:
            authorization_block = lifecycle_status_authorization_block(
                engine=engine,
                arguments=arguments,
                scheduler_target_tool=scheduler_target_tool,
                progress_target_tool=progress_target_tool,
            )
            if authorization_block is not None:
                return authorization_block
        scheduler = (
            lifecycle_delegate_tool(
                server="remote-cluster",
                tool="remote_gaussian_status",
                arguments=scheduler_args,
            )
            if include_scheduler and (job_ids or scheduler_args.get("fixture_stdout"))
            else lifecycle_skip("job_ids_missing_or_scheduler_disabled", server="remote-cluster")
        )
        progress = (
            lifecycle_delegate_tool(
                server="gaussian",
                tool="remote_gaussian_progress",
                arguments=progress_args,
            )
            if include_progress and progress_args.get("job_ids")
            else lifecycle_skip(
                "job_ids_missing_or_progress_disabled",
                server="gaussian",
                tool="remote_gaussian_progress",
            )
        )
    monitoring = lifecycle_monitoring_evidence_summary(
        scheduler=scheduler,
        progress=progress,
    )
    observation = scheduler_observation(scheduler, job_ids)
    diagnosis = quantum_failure_diagnosis(
        engine=engine,
        observation=observation,
        arguments=arguments,
        remote_root=REMOTE_PROJECT_ROOT,
        run_remote=run_remote_process,
    )
    return {
        "status": monitoring["status"],
        "schema_version": "chem_compute_real_run_status.v1",
        "engine": engine,
        "action": "status",
        "scheduler": scheduler,
        "scheduler_observation": observation,
        "job_ids": job_ids,
        **({"job_id": job_ids[0]} if len(job_ids) == 1 else {}),
        "scheduler_terminal_confirmed": observation["terminal_confirmed"],
        **({"failure_diagnosis": diagnosis} if diagnosis is not None else {}),
        "progress": progress,
        **({"monitor_snapshot": monitor_snapshot} if monitor_snapshot is not None else {}),
        "monitoring_evidence_status": monitoring["monitoring_evidence_status"],
        "status_evidence_complete": monitoring["status_evidence_complete"],
        "status_evidence_blockers": monitoring["status_evidence_blockers"],
        "scheduler_evidence_observed": monitoring["scheduler_evidence_observed"],
        "engine_progress_evidence_observed": monitoring["engine_progress_evidence_observed"],
        "status_evidence_required": monitoring["status_evidence_required"],
        "side_effects_executed": False,
        "mutating_side_effects_executed": False,
        **lifecycle_boundary_fields(),
    }


def chem_compute_real_run_preview(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    path = optional_string(arguments.get("path")) or optional_string(arguments.get("log_path"))
    if not path:
        return lifecycle_planned_response(
            engine=engine,
            action="preview",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["preview_path_required"]},
        )
    if engine == "gaussian":
        server = "remote-cluster"
        tool = "remote_gaussian_tail_log"
        target_args = {
            "target": arguments.get("target"),
            "backend": arguments.get("backend"),
            "log_path": path,
            "lines": arguments.get("lines") or 200,
        }
    elif engine == "vasp":
        server = "remote-cluster"
        tool = "remote_tail_file"
        target_args = {
            "target": arguments.get("target"),
            "path": path,
            "lines": arguments.get("lines") or 200,
        }
    else:
        return lifecycle_planned_response(
            engine=engine,
            action="preview",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )
    target_args = {key: value for key, value in target_args.items() if value is not None}
    target_tool = lifecycle_target_tool(server, tool, target_args)
    if not bool(arguments.get("execute")):
        return lifecycle_planned_response(
            engine=engine,
            action="preview",
            target_tool=target_tool,
            extra={"preview_execution_required": True},
        )
    backend = str(arguments.get("backend") or "remote").lower()
    ticket_path_value = optional_string(arguments.get("authorization_ticket_path"))
    # Log tailing is read-only.  It may proceed without a user-authored
    # ticket; remote path and transport checks remain enforced by the target
    # tool.  Explicit ticket paths are still validated below.
    if backend != "local" and ticket_path_value:
        ticket_path = Path(ticket_path_value).expanduser()
        if not ticket_path.exists() or not ticket_path.is_file():
            return lifecycle_planned_response(
                engine=engine,
                action="preview",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "blockers": ["authorization_ticket_path_missing"],
                    "authorization_ticket_path": str(ticket_path),
                    "authorization_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "read_only_preview_executed": False,
                    "remote_read_executed": False,
                    "claim_release_performed": False,
                },
            )
    delegated = lifecycle_delegate_tool(server=server, tool=tool, arguments=target_args)
    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    preview_succeeded = delegated.get("call_status") == "ok" and str(
        result.get("status") or ""
    ).lower() in {"ok", "completed", "partial_ok"}
    return lifecycle_result_response(
        engine=engine,
        action="preview",
        target_tool=target_tool,
        delegated=delegated,
        extra={
            "read_only_preview_executed": preview_succeeded,
            "remote_read_executed": backend != "local" and preview_succeeded,
        },
    )


def chem_compute_real_run_collect(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    require_authenticated_source = arguments.get("require_authenticated_source", False)
    if type(require_authenticated_source) is not bool:
        return {"status": "BLOCK", "blockers": ["authenticated_source_requirement_invalid"]}
    _source_attestation, source_attestation_error = (
        _validate_remote_collection_source_attestation_argument(arguments.get("source_attestation"))
    )
    if source_attestation_error is not None:
        return source_attestation_error
    if _source_attestation is not None:
        return {
            "status": "BLOCK",
            "blockers": ["source_attestation_verifier_unavailable"],
            "collection_origin": "generic_remote_transfer",
            "source_issuance_authenticated": False,
        }
    if arguments.get("collector") == "vasp_submission":
        from servers.vasp_submission_outputs import vasp_submission_outputs

        if engine != "vasp":
            return {"status": "BLOCK", "blockers": ["original_vasp_submission_required"]}
        if any(
            arguments.get(name) is not None
            for name in (
                "target",
                "backend",
                "remote_workdir",
                "local_dir",
                "artifact_names",
                "canonical_input",
                "authorization_ticket",
                "authorization_ticket_path",
            )
        ):
            return {
                "status": "BLOCK",
                "blockers": ["original_submission_identity_override_forbidden"],
            }
        payload = arguments.get("submission_output")
        if not isinstance(payload, dict):
            return {"status": "BLOCK", "blockers": ["original_submission_output_request_required"]}
        if payload.get("operation") == "parse":
            return {"status": "BLOCK", "blockers": ["original_submission_parse_facade_required"]}
        # The outer facade owns execution/preview intent; nested data cannot opt in.
        response = vasp_submission_outputs(
            {
                **payload,
                "execute": arguments.get("execute") is True,
                "dry_run": arguments.get("dry_run") is True or payload.get("dry_run") is True,
            }
        )
        if (
            require_authenticated_source
            and response.get("status") not in {"planned", "BLOCK"}
            and response.get("source_issuance_authenticated") is not True
        ):
            return {
                **response,
                "status": "BLOCK",
                "blockers": ["authenticated_source_issuance_missing"],
            }
        return response
    if arguments.get("collector") == "canonical_local":
        if require_authenticated_source:
            return {
                "status": "BLOCK",
                "blockers": ["authenticated_source_required_for_generic_collection"],
                "collection_origin": "local_import",
                "source_issuance_authenticated": False,
            }
        return collect_canonical_sources(
            engine=engine,
            payload=arguments.get("canonical_input"),
            execute=arguments.get("execute") is True and arguments.get("dry_run") is not True,
        )
    if engine == "vasp":
        tool = "remote_collect_vasp_artifacts"
    elif engine == "gaussian":
        tool = "remote_collect_gaussian_outputs"
    else:
        return lifecycle_planned_response(
            engine=engine,
            action="collect",
            target_tool={},
            status="BLOCK",
            extra={
                "blockers": ["no_registered_collect_tool_for_engine"],
                "supported_collect_engines": ["vasp", "gaussian"],
                "gap": lifecycle_mcp_acceptance_gap(
                    engine=engine,
                    lifecycle_stage="collected",
                    missing_tool_or_gate="engine_collect_tool",
                    required_behavior=(
                        "Collect engine outputs through an authorization-aware MCP tool "
                        "that returns artifact names, hashes, and a transfer manifest."
                    ),
                    candidate_test=(
                        f"test_compute_router_real_run_collect_reports_standard_gap_for_{engine}"
                    ),
                ),
            },
        )
    if require_authenticated_source:
        return lifecycle_planned_response(
            engine=engine,
            action="collect",
            target_tool=lifecycle_target_tool("remote-transfer", tool, {}),
            status="BLOCK",
            extra={
                "blockers": ["authenticated_source_required_for_generic_collection"],
                "collection_origin": "generic_remote_transfer",
                "source_issuance_authenticated": False,
            },
        )
    authorization_action = "vasp_collect_outputs" if engine == "vasp" else tool
    backend = str(arguments.get("backend") or "remote").lower()
    target_args = {
        "backend": backend,
        "target": arguments.get("target"),
        "remote_workdir": arguments.get("remote_workdir"),
        "local_dir": arguments.get("local_dir"),
        "artifact_names": arguments.get("artifact_names") or [],
    }
    if engine == "vasp":
        target_args["dry_run"] = arguments.get("dry_run", arguments.get("execute") is not True)
    for optional_key in ["recursive", "timeout_seconds", "resources"]:
        if optional_key in arguments and arguments[optional_key] is not None:
            target_args[optional_key] = arguments[optional_key]
    for optional_key in ["authorization_ticket", "authorization_ticket_path"]:
        if optional_key in arguments and arguments[optional_key] is not None:
            target_args[optional_key] = arguments[optional_key]
    target_args = {key: value for key, value in target_args.items() if value is not None}
    if arguments.get("dry_run") is True:
        return lifecycle_planned_response(
            engine=engine,
            action="collect",
            target_tool=lifecycle_target_tool("remote-transfer", tool, target_args),
            extra={
                "dry_run": True,
                "authorization_required": False,
                "transfer_execution_required": False,
                "remote_artifact_transfer_executed": False,
                "artifact_promotion_performed": False,
            },
        )
    internal_ticket: JsonDict | None = None
    if (
        backend != "local"
        and arguments.get("execute") is True
        and not optional_string(target_args.get("authorization_ticket_path"))
        and optional_string(arguments.get("project_root"))
    ):
        command_candidates: list[str] = []
        if (
            engine == "gaussian"
            and target_args.get("remote_workdir")
            and target_args.get("local_dir")
        ):
            artifact_names = target_args.get("artifact_names") or GAUSSIAN_COLLECT_DEFAULT_ARTIFACTS
            timeout_seconds = int(target_args.get("timeout_seconds") or 600)
            command_candidates.append(
                canonical_remote_mutation_command(
                    "remote_collect_gaussian_outputs",
                    backend=backend,
                    target=normalize_remote_target(target_args.get("target")),
                    remote_workdir=str(target_args["remote_workdir"]),
                    local_dir=str(Path(str(target_args["local_dir"])).resolve()),
                    artifact_names=artifact_names,
                    recursive=bool(target_args.get("recursive")),
                    timeout_seconds=timeout_seconds,
                    resources=dict(target_args.get("resources") or {}),
                    expected_artifacts=artifact_names,
                )
            )
        internal_ticket = issue_project_operation_ticket(
            arguments,
            action=authorization_action,
            engine=engine,
            operation="collect",
            target=optional_string(arguments.get("target")),
            remote_paths=[
                str(value)
                for value in [target_args.get("remote_workdir")]
                if optional_string(value)
            ],
            expected_artifacts=[
                str(item)
                for item in (
                    target_args.get("artifact_names")
                    or (GAUSSIAN_COLLECT_DEFAULT_ARTIFACTS if engine == "gaussian" else [])
                )
            ],
            command_candidates=command_candidates,
        )
        if internal_ticket.get("status") == "authorized":
            target_args["authorization_ticket_path"] = internal_ticket["ticket_path"]
        else:
            return lifecycle_planned_response(
                engine=engine,
                action="collect",
                target_tool=lifecycle_target_tool("remote-transfer", tool, target_args),
                status="BLOCK",
                extra={
                    "blockers": list(internal_ticket.get("blockers") or ["project_lease_required"]),
                    "authorization": internal_ticket,
                    "authorization_required": True,
                    "transfer_execution_required": True,
                    "remote_artifact_transfer_executed": False,
                },
            )
    target_tool = lifecycle_target_tool("remote-transfer", tool, target_args)
    if arguments.get("execute") is False:
        return lifecycle_planned_response(
            engine=engine,
            action="collect",
            target_tool=target_tool,
            extra={"transfer_execution_required": True},
        )
    if engine == "gaussian" and arguments.get("execute") is not True:
        return lifecycle_planned_response(
            engine=engine,
            action="collect",
            target_tool=target_tool,
            extra={"transfer_execution_required": True},
        )
    if backend != "local" and arguments.get("execute") is True:
        ticket_path_value = optional_string(target_args.get("authorization_ticket_path"))
        if ticket_path_value and not Path(ticket_path_value).expanduser().is_file():
            return lifecycle_planned_response(
                engine=engine,
                action="collect",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "blockers": ["authorization_ticket_path_missing"],
                    "authorization_ticket_path": str(Path(ticket_path_value).expanduser()),
                    "authorization_required": True,
                    "transfer_execution_required": True,
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "remote_artifact_transfer_executed": False,
                    "artifact_promotion_performed": False,
                    "can_promote_to_success": False,
                },
            )
        authorization = validate_remote_authorization(target_args, action=authorization_action)
        if authorization.get("status") != "authorized":
            return lifecycle_planned_response(
                engine=engine,
                action="collect",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "blockers": list(
                        authorization.get("blockers") or ["authorization_ticket_required"]
                    ),
                    "authorization": authorization,
                    "transfer_execution_required": True,
                    "remote_artifact_transfer_executed": False,
                },
            )
    delegated = lifecycle_delegate_tool(
        server="remote-transfer",
        tool=tool,
        arguments=target_args,
    )
    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    result_status_text = str(result.get("status") or "").lower()
    collect_succeeded = delegated.get("call_status") == "ok" and result_status_text in {
        "ok",
        "dry_run",
        "collected",
    }
    transfer_executed = (
        backend != "local"
        and arguments.get("execute") is True
        and collect_succeeded
        and result_status_text not in {"dry_run", "planned"}
    )
    return lifecycle_result_response(
        engine=engine,
        action="collect",
        target_tool=target_tool,
        delegated=delegated,
        extra={
            "artifact_promotion_performed": False,
            "collection_origin": "generic_remote_transfer",
            "source_issuance_authenticated": False,
            **({"internal_authorization": internal_ticket} if internal_ticket else {}),
            "remote_artifact_transfer_executed": transfer_executed,
        },
    )


def vasp_parse_tool_name(value: object) -> str:
    parser = str(value or "vasprun").strip().lower().replace("-", "_")
    mapping = {
        "vasprun": "vasp_parse_vasprun",
        "vasprun_xml": "vasp_parse_vasprun",
        "oszicar": "vasp_parse_oszicar",
        "outcar": "vasp_parse_outcar_summary",
        "outcar_summary": "vasp_parse_outcar_summary",
    }
    return mapping.get(parser, parser if parser.startswith("vasp_parse_") else "vasp_parse_vasprun")


def gaussian_parse_tool_selection(value: object) -> tuple[str | None, str | None, str | None]:
    parser = str(value or "text_summary").strip().lower().replace("-", "_")
    mapping = {
        "summary": ("gaussian_parse_log_summary", "text_summary", "text log summary"),
        "text": ("gaussian_parse_log_summary", "text_summary", "text log summary"),
        "text_summary": ("gaussian_parse_log_summary", "text_summary", "text log summary"),
        "log": ("gaussian_parse_log_summary", "text_summary", "text log summary"),
        "log_summary": ("gaussian_parse_log_summary", "text_summary", "text log summary"),
        "gaussian_parse_log_summary": (
            "gaussian_parse_log_summary",
            "text_summary",
            "text log summary",
        ),
        "cclib": ("gaussian_parse_fchk_with_cclib", "cclib", "cclib fchk parser"),
        "fchk": ("gaussian_parse_fchk_with_cclib", "cclib", "cclib fchk parser"),
        "cclib_fchk": ("gaussian_parse_fchk_with_cclib", "cclib", "cclib fchk parser"),
        "fchk_cclib": ("gaussian_parse_fchk_with_cclib", "cclib", "cclib fchk parser"),
        "gaussian_parse_fchk_with_cclib": (
            "gaussian_parse_fchk_with_cclib",
            "cclib",
            "cclib fchk parser",
        ),
    }
    return mapping.get(parser, (None, None, None))


def parser_backend_receipt(
    *, engine: str, tool: str, backend: str, backend_detail: str
) -> JsonDict:
    return {
        "engine": engine,
        "tool": tool,
        "backend": backend,
        "backend_detail": backend_detail,
        "parser_success_is_scientific_success": False,
        "normal_termination_is_scientific_success": False,
        "result_qualification_required": True,
        "publication_ready": False,
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
    }


def lifecycle_parse_missing_input_response(
    *,
    engine: str,
    target_tool: JsonDict,
    receipt: JsonDict,
    missing_input_options: list[str],
) -> JsonDict:
    return lifecycle_planned_response(
        engine=engine,
        action="parse",
        target_tool=target_tool,
        status="BLOCK",
        extra={
            "blockers": ["parse_required_input_missing"],
            "missing_input_options": missing_input_options,
            "parser_backend_receipt": receipt,
            "parser_success_is_scientific_success": False,
            "gap": lifecycle_mcp_acceptance_gap(
                engine=engine,
                lifecycle_stage="parsed",
                missing_tool_or_gate="parse_input",
                required_behavior=(
                    "Parse only when the required output path or bounded inline text is "
                    "provided, and return a structured blocker instead of raising an "
                    "exception."
                ),
                candidate_test=("test_compute_router_lifecycle_facades_route_without_promotion"),
            ),
        },
    )


def chem_compute_real_run_parse(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    if arguments.get("parser") == "vasp_submission":
        from servers.vasp_submission_outputs import vasp_submission_outputs

        if engine != "vasp":
            return {"status": "BLOCK", "blockers": ["original_vasp_submission_required"]}
        allowed = {"engine", "parser", "submission_output", "execute", "dry_run"}
        if any(value is not None and key not in allowed for key, value in arguments.items()):
            return {
                "status": "BLOCK",
                "blockers": ["original_submission_identity_override_forbidden"],
            }
        payload = arguments.get("submission_output")
        if not isinstance(payload, dict) or payload.get("operation") != "parse":
            return {"status": "BLOCK", "blockers": ["original_submission_parse_request_required"]}
        return vasp_submission_outputs(
            {
                **payload,
                "execute": arguments.get("execute") is True,
                "dry_run": arguments.get("dry_run") is True or payload.get("dry_run") is True,
            }
        )
    if arguments.get("parser") == "canonical":
        return parse_canonical_result(
            engine=engine,
            payload=arguments.get("canonical_input"),
            execute=arguments.get("execute", True),
        )
    if engine == "gaussian":
        server = "gaussian"
        tool, backend, backend_detail = gaussian_parse_tool_selection(arguments.get("parser"))
        if not tool or not backend or not backend_detail:
            parser_name = str(arguments.get("parser") or "").strip() or "default"
            return lifecycle_planned_response(
                engine=engine,
                action="parse",
                target_tool={},
                status="BLOCK",
                extra={
                    "blockers": ["unsupported_gaussian_parser"],
                    "requested_parser": parser_name,
                    "supported_gaussian_parsers": [
                        "text_summary",
                        "log_summary",
                        "cclib_fchk",
                    ],
                    "gap": lifecycle_mcp_acceptance_gap(
                        engine=engine,
                        lifecycle_stage="parsed",
                        missing_tool_or_gate=f"gaussian_parser:{parser_name}",
                        required_behavior=(
                            "Route Gaussian parsing through a registered parser backend and "
                            "return a parser receipt that keeps parser success separate from "
                            "scientific qualification."
                        ),
                        candidate_test=(
                            "test_gaussian_real_run_parse_blocks_unknown_parser_backend"
                        ),
                    ),
                },
            )
        target_args = {
            key: arguments[key]
            for key in ["path", "log_text", "max_bytes", "python", "timeout_seconds"]
            if key in arguments and arguments[key] is not None
        }
        if backend == "cclib":
            target_args["use_cclib"] = True
    elif engine == "vasp":
        server = "vasp"
        tool = vasp_parse_tool_name(arguments.get("parser"))
        backend = tool.removeprefix("vasp_parse_")
        backend_detail = "VASP parser"
        target_args = {
            key: arguments[key]
            for key in ["path", "max_bytes"]
            if key in arguments and arguments[key] is not None
        }
    else:
        return lifecycle_planned_response(
            engine=engine,
            action="parse",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )
    target_tool = lifecycle_target_tool(server, tool, target_args)
    receipt = parser_backend_receipt(
        engine=engine,
        tool=tool,
        backend=backend,
        backend_detail=backend_detail,
    )
    if engine == "gaussian":
        input_options = ["path"] if backend == "cclib" else ["path", "log_text"]
        if not any(optional_string(target_args.get(key)) for key in input_options):
            return lifecycle_parse_missing_input_response(
                engine=engine,
                target_tool=target_tool,
                receipt=receipt,
                missing_input_options=input_options,
            )
    elif not optional_string(target_args.get("path")):
        return lifecycle_parse_missing_input_response(
            engine=engine,
            target_tool=target_tool,
            receipt=receipt,
            missing_input_options=["path"],
        )
    if arguments.get("execute") is False:
        return lifecycle_planned_response(
            engine=engine,
            action="parse",
            target_tool=target_tool,
            extra={"parser_backend_receipt": receipt},
        )
    delegated = lifecycle_delegate_tool(server=server, tool=tool, arguments=target_args)
    return lifecycle_result_response(
        engine=engine,
        action="parse",
        target_tool=target_tool,
        delegated=delegated,
        extra={"parser_backend_receipt": receipt},
    )


def gaussian_gate_tool_for_family(task_family: str) -> str:
    family = task_family.strip().lower().replace("-", "_")
    mapping = {
        "sp": "gaussian_gate_single_point",
        "single_point": "gaussian_gate_single_point",
        "opt": "gaussian_gate_minimum",
        "freq": "gaussian_gate_thermochemistry",
        "opt_freq": "gaussian_gate_thermochemistry",
        "ts": "gaussian_gate_transition_state",
        "transition_state": "gaussian_gate_transition_state",
        "irc": "gaussian_gate_irc",
        "scan": "gaussian_gate_scan",
        "td": "gaussian_gate_tddft",
        "tddft": "gaussian_gate_tddft",
        "nmr": "gaussian_gate_nmr",
        "oniom": "gaussian_gate_oniom",
        "counterpoise": "gaussian_gate_counterpoise",
    }
    return mapping.get(family, "gaussian_gate_single_point")


def chem_compute_real_run_qualify(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    if arguments.get("parser") == "canonical":
        return parse_canonical_result(
            engine=engine,
            payload=arguments.get("canonical_input"),
            action="qualification",
            execute=arguments.get("execute", True),
        )
    task_family = optional_string(arguments.get("task_family")) or "static"
    gate_args = dict(arguments.get("gate_arguments") or {})
    if engine == "vasp":
        server = "vasp"
        tool = optional_string(arguments.get("gate_tool")) or "vasp_acceptance_by_family"
        target_args = {
            "workdir": arguments.get("workdir"),
            "task_family": task_family,
            **gate_args,
        }
    elif engine == "gaussian":
        server = "gaussian"
        tool = optional_string(arguments.get("gate_tool")) or gaussian_gate_tool_for_family(
            task_family
        )
        target_args = gate_args
    else:
        return lifecycle_planned_response(
            engine=engine,
            action="qualify",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )
    target_tool = lifecycle_target_tool(server, tool, target_args)
    if arguments.get("execute") is False:
        return lifecycle_planned_response(
            engine=engine,
            action="qualify",
            target_tool=target_tool,
            extra={"claim_release_performed": False},
        )
    evidence_keys = [
        "path",
        "log_text",
        "parsed_result_ref",
        "collected_manifest_ref",
        "parser_backend_receipt",
        "parser_receipt",
        "result_manifest_ref",
    ]
    if engine == "vasp":
        has_evidence = bool(
            optional_string(arguments.get("workdir"))
        ) or has_any_lifecycle_evidence(arguments, gate_args, evidence_keys)
        missing_options = [
            "workdir",
            "parsed_result_ref",
            "collected_manifest_ref",
            "gate_arguments",
        ]
    else:
        has_evidence = bool(gate_args) or has_any_lifecycle_evidence(
            arguments, gate_args, evidence_keys
        )
        missing_options = [
            "path",
            "log_text",
            "parsed_result_ref",
            "collected_manifest_ref",
            "gate_arguments",
        ]
    if not has_evidence:
        return lifecycle_qualification_missing_input_response(
            engine=engine,
            target_tool=target_tool,
            missing_input_options=missing_options,
        )
    delegated = lifecycle_delegate_tool(server=server, tool=tool, arguments=target_args)
    return lifecycle_qualification_response(
        engine=engine,
        target_tool=target_tool,
        delegated=delegated,
        extra={"claim_release_performed": False},
    )


def chem_compute_real_run_record(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    if engine not in {"vasp", "gaussian"}:
        return lifecycle_planned_response(
            engine=engine,
            action="record",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )
    target_args = {
        key: arguments[key]
        for key in [
            "ticket_path",
            "run_id",
            "command",
            "status",
            "job_id",
            "job_ids",
            "return_code",
            "stdout_summary",
            "stderr_summary",
            "artifact_ids",
            "outcome_summary",
            "resource_usage_summary",
            "qualification_status",
            "append_registry",
        ]
        if key in arguments and arguments[key] is not None
    }
    missing = [
        key
        for key in ["ticket_path", "run_id", "command", "status"]
        if not optional_string(target_args.get(key))
    ]
    target_tool = lifecycle_target_tool(
        "authorization", "authorization_record_execution", target_args
    )
    if missing:
        return lifecycle_planned_response(
            engine=engine,
            action="record",
            target_tool=target_tool,
            status="BLOCK",
            extra={"blockers": ["record_required_fields_missing"], "missing_fields": missing},
        )
    missing_evidence = []
    job_ids = [str(item) for item in target_args.get("job_ids") or []]
    if optional_string(target_args.get("job_id")):
        job_ids.append(str(target_args["job_id"]))
    if not job_ids:
        missing_evidence.append("job_id_or_job_ids")
    if not [str(item) for item in target_args.get("artifact_ids") or []]:
        missing_evidence.append("artifact_ids")
    if (
        target_args.get("return_code") is None
        and not optional_string(target_args.get("outcome_summary"))
        and not optional_string(target_args.get("qualification_status"))
    ):
        missing_evidence.append("outcome_summary_or_return_code")
    if arguments.get("execute") is True and missing_evidence:
        return lifecycle_planned_response(
            engine=engine,
            action="record",
            target_tool=target_tool,
            status="BLOCK",
            extra={
                "blockers": ["record_required_evidence_missing"],
                "missing_evidence": missing_evidence,
                "record_side_effect_executed": False,
                "remote_or_scheduler_side_effects_executed": False,
                "record_is_claim_evidence": False,
                "claim_release_performed": False,
            },
        )
    if arguments.get("execute") is not True:
        return lifecycle_planned_response(
            engine=engine,
            action="record",
            target_tool=target_tool,
            extra={
                "record_execution_required": True,
                "append_registry_requested": bool(target_args.get("append_registry")),
            },
        )
    ticket_path = Path(str(target_args["ticket_path"])).expanduser()
    if not ticket_path.exists() or not ticket_path.is_file():
        return lifecycle_planned_response(
            engine=engine,
            action="record",
            target_tool=target_tool,
            status="BLOCK",
            extra={
                "blockers": ["authorization_ticket_path_missing"],
                "ticket_path": str(ticket_path),
                "record_side_effect_executed": False,
                "remote_or_scheduler_side_effects_executed": False,
                "record_is_claim_evidence": False,
                "claim_release_performed": False,
            },
        )
    delegated = lifecycle_delegate_tool(
        server="authorization",
        tool="authorization_record_execution",
        arguments=target_args,
    )
    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    record_written = delegated.get("call_status") == "ok" and result.get("status") == "ok"
    return {
        "status": "ok" if record_written else "BLOCK",
        "schema_version": "chem_compute_real_run_record.v1",
        "engine": engine,
        "action": "record",
        "target_tool": target_tool,
        "result": delegated.get("result"),
        "target_call_status": delegated.get("call_status"),
        "target_result_status": result.get("status"),
        "side_effects_executed": record_written,
        "mutating_side_effects_executed": record_written,
        "record_side_effect_executed": record_written,
        "remote_or_scheduler_side_effects_executed": False,
        "record_is_claim_evidence": False,
        "claim_release_performed": False,
        **lifecycle_boundary_fields(),
    }


def chem_compute_real_run_cancel(arguments: JsonDict) -> JsonDict:
    if arguments.get("task_id") or arguments.get("task"):
        tool = next(
            tool
            for tool in project_task_tools(run_remote_process)
            if tool.name == "chem_compute_project_cancel"
        )
        return tool.handler(arguments)
    engine = normalize_engine_name(arguments.get("engine"))
    job_id = optional_string(arguments.get("job_id"))
    if engine != "gaussian":
        blocker = (
            "no_registered_cancel_tool_for_engine" if engine == "vasp" else "unsupported_engine"
        )
        return lifecycle_planned_response(
            engine=engine,
            action="cancel",
            target_tool={},
            status="BLOCK",
            extra={
                "blockers": [blocker],
                "supported_cancel_engines": ["gaussian"],
                "manual_scheduler_cancel_requires_direct_authorized_tool": engine == "vasp",
                "gap": lifecycle_mcp_acceptance_gap(
                    engine=engine,
                    lifecycle_stage="cancelled",
                    missing_tool_or_gate="remote_cancel_own_vasp_job"
                    if engine == "vasp"
                    else "engine_cancel_tool",
                    required_behavior=(
                        "Cancel scheduler jobs only through an authorization-gated MCP "
                        "tool that records the requested job id, ticket, and outcome."
                    ),
                    candidate_test=(
                        f"test_compute_router_real_run_cancel_reports_standard_gap_for_{engine}"
                    ),
                ),
            },
        )
    target_args = {
        key: arguments[key]
        for key in [
            "target",
            "scheduler",
            "job_id",
            "remote_workdir",
            "authorization_ticket",
            "authorization_ticket_path",
            "timeout_seconds",
        ]
        if key in arguments and arguments[key] is not None
    }
    target_tool = lifecycle_target_tool(
        "remote-cluster", "remote_cancel_own_gaussian_job", target_args
    )
    if not job_id:
        return lifecycle_planned_response(
            engine=engine,
            action="cancel",
            target_tool=target_tool,
            status="BLOCK",
            extra={"blockers": ["cancel_job_id_required"]},
        )
    if arguments.get("execute") is not True:
        return lifecycle_planned_response(
            engine=engine,
            action="cancel",
            target_tool=target_tool,
            extra={
                "cancel_execution_required": True,
                "authorization_required": True,
                "remote_scheduler_mutation_planned": True,
            },
        )
    ticket_path_value = optional_string(target_args.get("authorization_ticket_path"))
    if not target_args.get("authorization_ticket") and not ticket_path_value:
        return lifecycle_planned_response(
            engine=engine,
            action="cancel",
            target_tool=target_tool,
            status="BLOCK",
            extra={
                "blockers": ["authorization_ticket_required"],
                "authorization_required": True,
                "side_effects_executed": False,
                "mutating_side_effects_executed": False,
                "remote_scheduler_mutation_executed": False,
                "claim_release_performed": False,
            },
        )
    if ticket_path_value:
        ticket_path = Path(ticket_path_value).expanduser()
        if not ticket_path.exists() or not ticket_path.is_file():
            return lifecycle_planned_response(
                engine=engine,
                action="cancel",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "blockers": ["authorization_ticket_path_missing"],
                    "authorization_ticket_path": str(ticket_path),
                    "side_effects_executed": False,
                    "mutating_side_effects_executed": False,
                    "remote_scheduler_mutation_executed": False,
                    "claim_release_performed": False,
                },
            )
    delegated = lifecycle_delegate_tool(
        server="remote-cluster",
        tool="remote_cancel_own_gaussian_job",
        arguments=target_args,
    )
    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    cancelled = delegated.get("call_status") == "ok" and result.get("status") == "cancelled"
    return lifecycle_result_response(
        engine=engine,
        action="cancel",
        target_tool=target_tool,
        delegated=delegated,
        extra={
            "status": "cancelled" if cancelled else "BLOCK",
            "side_effects_executed": cancelled,
            "mutating_side_effects_executed": cancelled,
            "remote_scheduler_mutation_executed": cancelled,
            "authorization_preserved": True,
            "claim_release_performed": False,
        },
    )


def chem_compute_campaign_validate_ledger(arguments: JsonDict) -> JsonDict:
    ledger = dict(arguments.get("ledger") or {})
    tasks = [dict(task) for task in ledger.get("tasks") or []]
    required = ["task_id", "engine", "workdir", "state"]
    task_by_id = {str(task.get("task_id")): task for task in tasks if task.get("task_id")}
    findings: list[JsonDict] = []
    ready_task_ids: list[str] = []
    blocked_tasks: list[JsonDict] = []
    terminal_states = {"COMPLETED", "DONE", "CLOSED"}
    ready_states = {"STAGED", "READY", "PREPARED"}
    known_states = ready_states | terminal_states | {
        "PENDING",
        "SUBMITTED",
        "CONFIGURING",
        "RUNNING",
        "FAILED",
        "CANCELLED",
        "CANCELED",
        "BLOCKED",
    }
    for index, task in enumerate(tasks):
        task_id = str(task.get("task_id") or f"row-{index}")
        missing_fields = [field for field in required if not optional_string(task.get(field))]
        if missing_fields:
            findings.append(
                {
                    "task_id": task_id,
                    "severity": "BLOCK",
                    "code": "missing_required_fields",
                    "fields": missing_fields,
                }
            )
        deps = [str(dep) for dep in task.get("deps") or []]
        missing_deps = [dep for dep in deps if dep not in task_by_id]
        incomplete_deps = [
            dep
            for dep in deps
            if dep in task_by_id
            and str(task_by_id[dep].get("state") or "").upper() not in terminal_states
        ]
        dependency_blockers = {
            dep: list(_campaign_completion_receipt_blockers(task_by_id[dep], dep))
            for dep in deps
            if dep in task_by_id
        }
        dependency_blockers = {
            dep: blockers for dep, blockers in dependency_blockers.items() if blockers
        }
        if missing_deps or incomplete_deps or dependency_blockers:
            blocked_tasks.append(
                {
                    "task_id": task_id,
                    "missing_deps": missing_deps,
                    "incomplete_deps": incomplete_deps,
                    "dependency_blockers": dependency_blockers,
                }
            )
            continue
        state = str(task.get("state") or "").upper()
        if state in ready_states and not missing_fields:
            ready_task_ids.append(task_id)
        elif state and state not in known_states:
            blocked_tasks.append(
                {
                    "task_id": task_id,
                    "state": state,
                    "blockers": ["task_state_unrecognized"],
                }
            )
    return {
        "status": "ok" if not any(item["severity"] == "BLOCK" for item in findings) else "BLOCK",
        "campaign_id": ledger.get("campaign_id"),
        "task_count": len(tasks),
        "ready_task_ids": ready_task_ids,
        "blocked_tasks": blocked_tasks,
        "findings": findings,
        "schema": {
            "required_task_fields": required,
            "optional_task_fields": [
                "deps",
                "job_id",
                "job_name",
                "input_hash",
                "gate",
                "evidence",
                "artifacts",
                "recovery",
            ],
            "gate_statuses": [
                "PASS",
                "PASS_WITH_CAVEAT",
                "REWORKABLE_FAIL",
                "SCIENTIFIC_BLOCK",
                "PENDING",
            ],
        },
        "can_promote_to_success": False,
    }


def chem_compute_campaign_evaluate_resource_policy(arguments: JsonDict) -> JsonDict:
    nodes = [dict(node) for node in arguments.get("nodes") or []]
    active_jobs = [dict(job) for job in arguments.get("active_jobs") or []]
    policy = dict(arguments.get("policy") or {})
    allowed_classes = {
        int(value)
        for value in policy.get("allowed_node_classes") or []
        if str(value).strip().isdigit()
    }
    avoid_regex = optional_string(policy.get("avoid_job_name_regex"))
    avoid_pattern = re.compile(avoid_regex, flags=re.I) if avoid_regex else None
    avoided_nodes = nodes_with_matching_jobs(active_jobs, avoid_pattern)
    eligible: list[JsonDict] = []
    rejected: list[JsonDict] = []
    for node in nodes:
        reasons: list[str] = []
        node_name = str(node.get("node") or "")
        node_class = int(node.get("node_class") or node.get("cpus") or 0)
        if allowed_classes and node_class not in allowed_classes:
            reasons.append("node_class_not_allowed")
        if policy.get("only_idle_nodes") and "idle" not in str(node.get("state") or "").lower():
            reasons.append("node_not_idle")
        if (
            policy.get("require_full_node_eligible", True)
            and node.get("eligible_for_full_node_submit") is False
        ):
            reasons.append("not_full_node_eligible")
        if policy.get("avoid_nodes_with_running_jobs") and node_name in avoided_nodes:
            reasons.append("node_has_avoided_running_job")
        row = {
            "node": node_name,
            "node_class": node_class or None,
            "eligible_partitions": node.get("eligible_partitions") or node.get("partitions") or [],
            "evidence": {
                "source_node": node,
                "matching_jobs": avoided_nodes.get(node_name, []),
            },
        }
        if reasons:
            rejected.append({**row, "reasons": reasons})
        else:
            eligible.append(row)
    return {
        "status": "ok",
        "eligible_nodes": eligible,
        "rejected_nodes": rejected,
        "policy": policy,
        "can_promote_to_success": False,
    }


def nodes_with_matching_jobs(
    jobs: list[JsonDict], pattern: re.Pattern[str] | None
) -> dict[str, list[JsonDict]]:
    matched: dict[str, list[JsonDict]] = {}
    for job in jobs:
        if str(job.get("state") or "").upper() not in {"RUNNING", "CONFIGURING"}:
            continue
        if pattern is not None and not pattern.search(str(job.get("name") or "")):
            continue
        for node in re.findall(r"[A-Za-z]+[0-9]+|master", str(job.get("reason") or "")):
            matched.setdefault(node, []).append(job)
    return matched


def chem_compute_campaign_idempotency_check(arguments: JsonDict) -> JsonDict:
    task = dict(arguments.get("task") or {})
    active_jobs = [dict(job) for job in arguments.get("active_jobs") or []]
    ledger_tasks = [dict(item) for item in arguments.get("ledger_tasks") or []]
    existing = next(
        (
            job
            for job in [*active_jobs, *ledger_tasks]
            if campaign_job_matches_task(job, task)
            and str(job.get("state") or "").upper()
            in {"RUNNING", "PENDING", "SUBMITTED", "CONFIGURING"}
        ),
        None,
    )
    if existing:
        return {
            "status": "existing_active_job",
            "can_submit": False,
            "existing_job": existing,
            "blocking_reasons": ["existing_active_job_same_task"],
            "safe_replacement_required": True,
            "can_promote_to_success": False,
        }
    return {
        "status": "clear",
        "can_submit": True,
        "existing_job": None,
        "blocking_reasons": [],
        "safe_replacement_required": False,
        "can_promote_to_success": False,
    }


def campaign_job_matches_task(job: JsonDict, task: JsonDict) -> bool:
    for key in ["task_id", "workdir", "input_hash"]:
        if optional_string(task.get(key)) and optional_string(job.get(key)) == optional_string(
            task.get(key)
        ):
            return True
    job_name = optional_string(task.get("job_name")) or optional_string(task.get("task_id"))
    return bool(job_name and optional_string(job.get("name")) == job_name)


def chem_compute_campaign_discover_artifacts(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    engine = str(arguments.get("engine") or "").lower()
    artifact_patterns = {
        "log": ["*.log", "*.out"],
        "stderr": ["*.err"],
        "chk": ["*.chk"],
        "fchk": ["*.fchk"],
        "input": ["*.gjf", "*.com", "INCAR", "POSCAR"],
        "outcar": ["OUTCAR"],
        "oszicar": ["OSZICAR"],
        "contcar": ["CONTCAR"],
    }
    artifacts: JsonDict = {}
    for role, patterns in artifact_patterns.items():
        candidates: list[Path] = []
        for pattern in patterns:
            candidates.extend(path for path in workdir.glob(pattern) if path.is_file())
        if not candidates:
            continue
        chosen = max(candidates, key=lambda path: path.stat().st_mtime)
        artifacts[role] = {
            "path": str(chosen),
            "size": chosen.stat().st_size,
            "confidence": artifact_confidence(role=role, engine=engine, path=chosen),
            "candidates": [str(path) for path in sorted(candidates)],
        }
    return {
        "status": "ok" if workdir.exists() else "BLOCK",
        "workdir": str(workdir),
        "engine": engine or None,
        "artifacts": artifacts,
        "missing_core_roles": missing_core_artifact_roles(engine, artifacts),
        "can_promote_to_success": False,
    }


def artifact_confidence(*, role: str, engine: str, path: Path) -> str:
    if role in {"chk", "outcar", "oszicar", "contcar"}:
        return "high"
    if engine == "gaussian" and path.suffix.lower() in {".log", ".chk", ".gjf", ".com"}:
        return "high"
    if engine == "vasp" and path.name in {"OUTCAR", "OSZICAR", "CONTCAR", "INCAR", "POSCAR"}:
        return "high"
    return "medium"


def missing_core_artifact_roles(engine: str, artifacts: JsonDict) -> list[str]:
    if engine == "gaussian":
        required = ["log"]
    elif engine == "vasp":
        required = ["outcar", "oszicar"]
    else:
        required = []
    return [role for role in required if role not in artifacts]


def chem_compute_campaign_plan_followups(arguments: JsonDict) -> JsonDict:
    task = dict(arguments.get("task") or {})
    family = str(task.get("task_family") or task.get("family") or "").lower()
    gate = dict(task.get("gate") or {})
    status = str(gate.get("status") or task.get("gate_status") or "PENDING").upper()
    followups: list[JsonDict] = []
    caveats: list[str] = []
    if status == "PASS" and family in {"ts", "transition_state"}:
        status = "PASS_WITH_CAVEAT"
        caveats.append("ts_requires_irc_and_endpoint_followup")
        followups.extend(
            [
                {"type": "irc", "reason": "confirm_transition_state_connectivity"},
                {"type": "endpoint", "reason": "verify_irc_endpoints"},
            ]
        )
    if status == "PASS" and family in {"open_shell", "radical", "bs_singlet"}:
        status = "PASS_WITH_CAVEAT"
        caveats.append("open_shell_requires_stability_followup")
        followups.append({"type": "stability", "reason": "verify_wavefunction_stability"})
    if status == "PASS" and family == "scan":
        caveats.append("scan_requires_point_gate_review")
    return {
        "status": "ok",
        "task_id": task.get("task_id"),
        "gate_status": status,
        "required_followups": followups,
        "caveats": caveats,
        "can_promote_to_success": False,
    }


def chem_compute_campaign_record_recovery_lineage(arguments: JsonDict) -> JsonDict:
    parent = dict(arguments.get("parent_task") or {})
    recovery = dict(arguments.get("recovery_task") or {})
    changed = dict(arguments.get("changed_parameters") or {})
    chemistry_keys = {"charge", "multiplicity", "geometry", "coordinates", "functional", "basis"}
    scientific_changed = any(key.lower() in chemistry_keys for key in changed)
    return {
        "status": "ok",
        "parent_task_id": parent.get("task_id"),
        "recovery_task_id": recovery.get("task_id"),
        "failure_class": optional_string(arguments.get("failure_class")),
        "changed_parameters": changed,
        "scientific_system_changed": scientific_changed,
        "lineage": {
            "supersedes": parent.get("task_id"),
            "recovery": recovery.get("task_id"),
            "same_workdir": parent.get("workdir") == recovery.get("workdir"),
        },
        "can_promote_to_success": False,
    }


def chem_compute_campaign_plan_dag(arguments: JsonDict) -> JsonDict:
    tasks = [dict(task) for task in arguments.get("tasks") or []]
    task_by_id = {str(task.get("task_id")): task for task in tasks if task.get("task_id")}
    terminal = {"COMPLETED", "DONE", "CLOSED"}
    active = {"RUNNING", "PENDING", "SUBMITTED", "CONFIGURING"}
    ready_states = {"STAGED", "READY", "PREPARED"}
    ready: list[str] = []
    blocked: list[str] = []
    dependency_blockers: dict[str, dict[str, list[str]]] = {}
    active_ids: list[str] = []
    closed: list[str] = []
    for task in tasks:
        task_id = str(task.get("task_id") or "")
        state = str(task.get("state") or "").upper()
        deps = [str(dep) for dep in task.get("deps") or []]
        blockers_by_dependency = {
            dep: list(_campaign_completion_receipt_blockers(task_by_id[dep], dep))
            for dep in deps
            if dep in task_by_id
        }
        blockers_by_dependency = {
            dep: blockers for dep, blockers in blockers_by_dependency.items() if blockers
        }
        dependency_blockers[task_id] = blockers_by_dependency
        deps_satisfied = len(deps) == len([dep for dep in deps if dep in task_by_id]) and not any(
            blockers_by_dependency.values()
        )
        if state in terminal:
            closed.append(task_id)
        elif state in active:
            active_ids.append(task_id)
        elif state in ready_states and deps_satisfied:
            ready.append(task_id)
        else:
            blocked.append(task_id)
    return {
        "status": "ok",
        "ready_task_ids": ready,
        "blocked_task_ids": blocked,
        "active_task_ids": active_ids,
        "closed_task_ids": closed,
        "dependency_blockers": {
            task_id: blockers
            for task_id, blockers in dependency_blockers.items()
            if blockers
        },
        "can_promote_to_success": False,
    }


def _campaign_completion_receipt_blockers(
    parent: Mapping[str, Any], dependency_task_id: str
) -> tuple[str, ...]:
    checked_parent = dict(parent)
    snapshot = checked_parent.get("monitor_snapshot")
    if isinstance(snapshot, Mapping):
        if snapshot.get("snapshot_stale") is True or str(
            snapshot.get("freshness_status") or ""
        ).casefold() in {"stale", "expired"}:
            checked_parent["snapshot_stale"] = True
        elif snapshot.get("freshness_status") is not None:
            checked_parent.setdefault("freshness_status", snapshot.get("freshness_status"))
    return completion_receipt_blockers(checked_parent, dependency_task_id=dependency_task_id)


def chem_compute_campaign_evaluate_triggers(arguments: JsonDict) -> JsonDict:
    metrics = dict(arguments.get("metrics") or {})
    triggers = [dict(trigger) for trigger in arguments.get("triggers") or []]
    triggered: list[JsonDict] = []
    not_triggered: list[JsonDict] = []
    for trigger in triggers:
        metric = str(trigger.get("metric") or "")
        actual = metrics.get(metric)
        ok = compare_trigger(actual, trigger)
        row = {**trigger, "actual": actual}
        if ok:
            triggered.append(row)
        else:
            not_triggered.append(row)
    return {
        "status": "ok",
        "triggered": triggered,
        "not_triggered": not_triggered,
        "can_promote_to_success": False,
    }


def compare_trigger(actual: Any, trigger: JsonDict) -> bool:
    op = str(trigger.get("op") or "==")
    expected = trigger.get("value", trigger.get("threshold"))
    try:
        if op == ">=":
            return float(actual) >= float(expected)
        if op == ">":
            return float(actual) > float(expected)
        if op == "<=":
            return float(actual) <= float(expected)
        if op == "<":
            return float(actual) < float(expected)
    except (TypeError, ValueError):
        return False
    return actual == expected


def chem_compute_campaign_evidence_matrix(arguments: JsonDict) -> JsonDict:
    rows: list[JsonDict] = []
    for task in [dict(item) for item in arguments.get("tasks") or []]:
        gate = dict(task.get("gate") or {})
        rows.append(
            {
                "task_id": task.get("task_id"),
                "claim": task.get("claim") or task.get("conclusion"),
                "gate_status": gate.get("status") or task.get("gate_status"),
                "warnings": gate.get("warnings") or [],
                "evidence": task.get("evidence") or [],
            }
        )
    return {"status": "ok", "rows": rows, "can_promote_to_success": False}


def chem_compute_campaign_hash_manifest(arguments: JsonDict) -> JsonDict:
    source_root = Path(str(arguments.get("source_root") or ".")).resolve()
    files: list[JsonDict] = []
    for raw_path in arguments.get("paths") or []:
        path = Path(str(raw_path)).resolve()
        if not path.is_file():
            files.append({"path": str(path), "status": "missing"})
            continue
        files.append(
            {
                "path": str(path),
                "relative_path": relative_path_or_name(path, source_root),
                "size": path.stat().st_size,
                "sha256": sha256_file(path),
                "status": "ok",
            }
        )
    return {
        "status": "ok" if all(item["status"] == "ok" for item in files) else "partial_ok",
        "source_root": str(source_root),
        "files": files,
        "can_promote_to_success": False,
    }


def chem_compute_campaign_plan_candidate_structures(arguments: JsonDict) -> JsonDict:
    campaign_id = optional_string(arguments.get("campaign_id"))
    remote_root = optional_string(arguments.get("remote_root")).rstrip("/")
    seeds = [dict(seed) for seed in arguments.get("seeds") or []]
    candidates: list[JsonDict] = []
    for seed in seeds:
        candidates.extend(build_candidate_structure_rows(seed, remote_root=remote_root))
    return {
        "status": "ok",
        "campaign_id": campaign_id or None,
        "candidate_count": len(candidates),
        "candidate_manifest": candidates,
        "schema": {
            "required_candidate_fields": [
                "task_id",
                "engine",
                "task_family",
                "workdir",
                "source_seed_id",
            ],
            "optional_candidate_fields": [
                "parent_task_id",
                "structure_source",
                "adsorbate",
                "site",
                "fragment",
                "scan",
                "selection_rationale",
            ],
        },
        "can_promote_to_success": False,
    }


def _research_blocked(
    reason: str,
    *,
    plan: JsonDict | None = None,
    receipt: JsonDict | None = None,
) -> JsonDict:
    plan_payload = plan if isinstance(plan, dict) else {}
    receipt_payload = receipt if isinstance(receipt, dict) else {}
    plan_id = receipt_payload.get("plan_id") or plan_payload.get("plan_id")
    information_requests = list(
        receipt_payload.get("information_requests") or plan_payload.get("needs_information") or []
    )
    blockers = list(receipt_payload.get("blockers") or [])
    if reason not in blockers:
        blockers.append(reason)
    return {
        "status": "blocked",
        "blockers": blockers,
        "plan": plan,
        "plan_id": plan_id,
        "planning_status": plan_payload.get("planning_status"),
        "execution_skipped_reason": reason,
        "failure_reason": reason,
        "next_action": "核对已保存的研究计划和当前作业状态后继续,不要重复提交。",
        "side_effects_executed": False,
        "can_promote_to_success": False,
        "publication_ready": False,
        "information_requests": information_requests,
        "clarification_requests": list(plan_payload.get("clarification_requests") or []),
        "current_stage": receipt_payload.get("current_stage"),
        "waiting_stages": list(receipt_payload.get("waiting_stages") or []),
        "failed_steps": list(receipt_payload.get("failed_steps") or []),
        "skipped_steps": list(receipt_payload.get("skipped_steps") or []),
        "needs_continuation": False,
        "needs_user_intervention": True,
        "resume_token": None,
        "qualification_ceiling": receipt_payload.get("qualification_ceiling", "not_qualified"),
    }


def _research_project_root(arguments: JsonDict) -> str:
    resources = arguments.get("available_resources") or {}
    declared = [
        value
        for value in (
            arguments.get("project_root"),
            resources.get("project_root"),
            resources.get("workspace_root"),
        )
        if value
    ]
    if not declared:
        declared = [os.environ.get("CHEM_COMPUTE_PROJECT_ROOT") or ""]
    if any(not isinstance(value, str) or not value.strip() for value in declared):
        raise ValueError("research_project_root_required")
    if len({str(Path(value).expanduser().resolve()) for value in declared}) != 1:
        raise ValueError("research_project_root_conflict")
    return declared[0]


def _research_persistence_error(exc: Exception) -> JsonDict:
    return {"status": "failed", "recoverable": False, "error": type(exc).__name__}


def _research_plan_view(plan: JsonDict) -> JsonDict:
    return {key: value for key, value in plan.items() if key != "latest_receipt"}


def _research_nonexecution_metadata(plan: JsonDict, *, execute_requested: bool) -> JsonDict:
    """Explain why a derived plan was returned without dispatching a project tool."""

    needs_information = list(plan.get("needs_information") or [])
    blockers = list(plan.get("blockers") or [])
    if blockers:
        reason = "blocked"
        next_action = "先处理 blockers 中的阻塞项,再重新生成研究计划;当前没有调用项目工具。"
    elif needs_information:
        reason = "needs_information"
        next_action = (
            "补充 information_requests 中列出的信息后重新调用科研入口;"
            "当前没有调用项目工具,也没有生成可继续执行的 resume_token。"
        )
    elif execute_requested:
        reason = "execution_not_started"
        next_action = "计划尚未进入执行阶段;先核对已保存计划和资源范围,再决定是否重新执行。"
    else:
        reason = "preview_only"
        next_action = "这是只读计划预览;确认资源和输入后以 execute=true 重新调用科研入口。"
    return {
        "plan_id": plan.get("plan_id"),
        "planning_status": plan.get("planning_status"),
        "execution_skipped_reason": reason,
        "next_action": next_action,
        "clarification_requests": list(plan.get("clarification_requests") or []),
        "resume_token": None,
        "needs_continuation": False,
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def _research_validate_step_scope(steps: list[Any], project_root: str) -> None:
    root = Path(project_root).expanduser().resolve()
    for step in steps:
        declared = step.arguments.get("project_root")
        if declared and Path(str(declared)).expanduser().resolve() != root:
            raise ValueError("research_project_root_conflict")


def _research_contains_redacted(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_research_contains_redacted(item) for item in value.values())
    if isinstance(value, list):
        return any(_research_contains_redacted(item) for item in value)
    return isinstance(value, str) and "[redacted]" in value


def _run_persisted_research(store, plan: JsonDict, request, *, previous=None) -> JsonDict:
    from chem_compute_campaign.autonomous_orchestration import (
        continue_autonomous_research,
        orchestrate_autonomous_research,
    )
    from chem_compute_campaign.workflow_recipe_registry import get_default_workflow_recipe_registry

    recipe_registry = get_default_workflow_recipe_registry()

    plan_id = plan["plan_id"]
    marker = {
        "status": "executing",
        "plan_id": plan_id,
        "completed_steps": [step.model_dump(mode="json") for step in previous.completed_steps]
        if previous
        else [],
        "current_stage": previous.current_stage if previous else None,
        "next_action": "正在推进;进程中断后先对账,禁止自动重放。",
    }
    # This write must succeed before creating or invoking any operation.
    store.write_receipt(plan_id, marker)
    tools = build_tools("compute")
    side_effects = False

    def invoke_project_tool(tool_name: str, tool_arguments: dict[str, Any]) -> JsonDict:
        nonlocal side_effects
        tool_arguments.setdefault("project_root", str(store.project_root))
        result = invoke_mcp_tool(
            "compute",
            tool_name,
            tools,
            tool_arguments,
            execution_mode=active_execution_mode() or configured_execution_mode(),
        )
        payload = result.get("payload")
        if isinstance(payload, dict):
            side_effects |= (
                payload.get("side_effects_executed") is True
                or payload.get("mutating_side_effects_executed") is True
            )
        if result.get("call_status") != "ok":
            error = dict(result.get("error") or {})
            return {
                "status": result.get("result_status") or "failed",
                "blockers": [error.get("code") or "project_tool_call_failed"],
                "details": error.get("details") or {},
            }
        return dict(payload) if isinstance(payload, dict) else {"status": "unknown"}

    receipt = (
        continue_autonomous_research(
            request, previous, invoke_project_tool, recipe_registry=recipe_registry
        )
        if previous
        else orchestrate_autonomous_research(
            request,
            invoke_project_tool,
            plan_id=plan_id,
            recipe_registry=recipe_registry,
        )
    )
    compact = {
        **receipt.model_dump(mode="json"),
        "side_effects_executed": side_effects,
        "can_promote_to_success": False,
        "publication_ready": False,
    }
    payload = {**compact, "plan": _research_plan_view(plan)}
    try:
        store.write_receipt(plan_id, compact)
    except (ValueError, OSError, TypeError) as exc:
        # Keep the on-disk executing marker. The returned outcome is evidence,
        # not permission to replay operations whose final save failed.
        return {
            **payload,
            **_research_blocked(
                "research_receipt_persistence_failed",
                plan=_research_plan_view(plan),
                receipt=compact,
            ),
            "execution_outcome": receipt.status,
            "side_effects_executed": side_effects,
            "next_action": "工具已调用,但保存回执失败;先核对现有作业,不要重新提交。",
            "plan_persistence": _research_persistence_error(exc),
        }
    payload["plan_persistence"] = {"status": "saved", "recoverable": True}
    return payload


def chem_compute_research_orchestrate(arguments: JsonDict) -> JsonDict:
    from chem_compute_campaign.autonomous_orchestration import (
        AutonomousResearchRequest,
        AutonomousToolStep,
        build_autonomous_research_plan,
        orchestrate_autonomous_research,
    )
    from chem_compute_campaign.workflow_recipe_registry import get_default_workflow_recipe_registry
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    try:
        project_root = _research_project_root(arguments)
    except (ValueError, TypeError, OSError) as exc:
        return _research_blocked(str(exc))
    recipe_registry = get_default_workflow_recipe_registry()
    recipe_id = arguments.get("recipe_id")
    if recipe_id is not None:
        if not isinstance(recipe_id, str):
            return _research_blocked("workflow_recipe_not_registered")
        try:
            recipe_registry.recipe(recipe_id, mode="preview")
        except (ValueError, TypeError) as exc:
            return _research_blocked(str(exc))
    recipe_inputs = arguments.get("recipe_inputs", {})
    if not isinstance(recipe_inputs, dict):
        return _research_blocked("workflow_recipe_inputs_invalid")
    try:
        resources = dict(arguments.get("available_resources") or {})
        if not resources:
            raise ValueError("available_resources must describe the allowed resource scope")
        resources.setdefault("project_root", project_root)
        request = AutonomousResearchRequest(
            research_question=str(arguments.get("research_question") or ""),
            characterization=arguments.get("characterization") or "",
            materials=[str(item) for item in arguments.get("materials") or []],
            available_resources=resources,
            execute_requested=arguments.get("execute") is True,
            recipe_id=recipe_id,
            recipe_inputs=recipe_inputs,
            steps=[
                AutonomousToolStep.model_validate(step) for step in arguments.get("steps") or []
            ],
        )
    except (ValueError, TypeError) as exc:
        return {
            **_research_blocked("invalid_research_orchestration_request"),
            "details": {"message": str(exc)},
        }
    try:
        plan = build_autonomous_research_plan(request, recipe_registry=recipe_registry)
    except (ValueError, TypeError) as exc:
        return _research_blocked(str(exc))
    plan_payload = plan.model_dump(mode="json")
    if request.recipe_id is None:
        plan_payload.pop("recipe_id", None)
        plan_payload.pop("recipe_inputs", None)
    execute = request.execute_requested and not plan.blockers and not plan.needs_information
    workflow_preview = None
    try:
        _research_validate_step_scope(plan.steps, project_root)
    except (ValueError, OSError, TypeError) as exc:
        return _research_blocked(str(exc), plan=plan_payload)
    try:
        store = ResearchPlanStore(project_root)
        if not execute:
            store.write(plan_payload)
            persistence = {"status": "saved", "recoverable": True}
            if request.recipe_id is not None:
                workflow_preview = orchestrate_autonomous_research(
                    request,
                    lambda *_: (_ for _ in ()).throw(
                        AssertionError("preview dispatched an adapter")
                    ),
                    plan_id=plan.plan_id,
                    recipe_registry=recipe_registry,
                )
        else:
            with store.execution_lock(plan.plan_id):
                store.write(plan_payload)
                saved = store.read(plan.plan_id)
                latest = saved.get("latest_receipt")
                if latest:
                    if latest.get("status") in {"waiting", "completed", "partial_failed"}:
                        return {
                            **latest,
                            "plan": _research_plan_view(saved),
                            "side_effects_executed": False,
                            "plan_persistence": {"status": "saved", "recoverable": True},
                        }
                    return {
                        **_research_blocked(
                            "research_execution_requires_reconciliation", plan=plan_payload
                        ),
                        "plan_id": plan.plan_id,
                        "plan_persistence": {"status": "saved", "recoverable": True},
                    }
                execution_request = request.model_copy(update={"steps": plan.steps})
                return _run_persisted_research(store, plan_payload, execution_request)
    except (ValueError, OSError, TypeError) as exc:
        persistence = _research_persistence_error(exc)
        if execute:
            return {
                **_research_blocked(
                    str(exc) if isinstance(exc, ValueError) else "research_plan_persistence_failed",
                    plan=plan_payload,
                ),
                "plan_persistence": persistence,
            }
    if plan.blockers:
        status = "blocked"
    elif plan.needs_information and request.execute_requested:
        status = "needs_information"
    else:
        status = "planned"
    return {
        **_research_nonexecution_metadata(
            plan_payload, execute_requested=request.execute_requested
        ),
        "status": status,
        "plan": plan_payload,
        "blockers": plan.blockers,
        "information_requests": plan.needs_information,
        "plan_persistence": persistence,
        "side_effects_executed": False,
        **(
            {
                "workflow_plan": workflow_preview.workflow_plan.model_dump(mode="json"),
                "stage_receipts": [
                    receipt.model_dump(mode="json") for receipt in workflow_preview.stage_receipts
                ],
            }
            if request.recipe_id is not None
            else {}
        ),
    }


def chem_compute_research_replan(arguments: JsonDict) -> JsonDict:
    """Safely replan a saved information-gap plan without dispatching tools."""

    from chem_compute_campaign.autonomous_orchestration import (
        AutonomousResearchPlan,
        replan_autonomous_research,
    )
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    try:
        project_root = _research_project_root(arguments)
        parent_plan_id = str(arguments.get("parent_plan_id") or "")
        if not parent_plan_id:
            raise ValueError("research_plan_parent_identity_missing")
        if arguments.get("execute") is True:
            return _research_blocked("clarification_replan_execution_not_supported")
        raw_answers = arguments.get("answers")
        if not isinstance(raw_answers, list):
            raise ValueError("clarification_answers_must_be_a_list")
        store = ResearchPlanStore(project_root)
        with store.execution_lock(parent_plan_id):
            parent_record = store.read(parent_plan_id)
            if parent_record is None:
                return _research_blocked("research_plan_missing")
            parent_payload = _research_plan_view(parent_record)
            parent = AutonomousResearchPlan.model_validate(parent_payload)
            child = replan_autonomous_research(parent, raw_answers)
            child_payload = child.model_dump(mode="json")
            _research_validate_step_scope(child.steps, project_root)
            store.write(child_payload)
            saved = store.read(child.plan_id)
            if saved is None:
                raise ValueError("research_replan_persistence_missing")
            saved_payload = _research_plan_view(saved)
            return {
                **_research_nonexecution_metadata(saved_payload, execute_requested=False),
                "status": ("needs_information" if child.needs_information else "planned"),
                "plan": saved_payload,
                "parent_plan_id": parent.plan_id,
                "information_requests": list(child.needs_information),
                "clarification_requests": list(saved_payload.get("clarification_requests") or []),
                "plan_persistence": {"status": "saved", "recoverable": True},
                "side_effects_executed": False,
            }
    except (ValueError, TypeError, OSError) as exc:
        return {
            **_research_blocked(
                str(exc) if isinstance(exc, ValueError) else "research_replan_failed"
            ),
            "plan_persistence": _research_persistence_error(exc),
            "side_effects_executed": False,
        }


def chem_compute_research_list_plans(arguments: JsonDict) -> JsonDict:
    """Discover persisted plan identities without entering the execution path."""
    from chem_compute_ops.research_plan_store import ResearchPlanStore, ResearchPlanStoreError

    try:
        project_root = _research_project_root(arguments)
        status = arguments.get("status")
        if status is not None and not isinstance(status, str):
            raise ValueError("research_plan_status_invalid")
        limit = arguments.get("limit", 50)
        result = ResearchPlanStore(project_root).list_summaries(status=status, limit=limit)
    except (ResearchPlanStoreError, ValueError, OSError, TypeError) as exc:
        reason = (
            str(exc)
            if isinstance(exc, (ResearchPlanStoreError, ValueError))
            else "research_plan_list_failed"
        )
        return {
            **_research_blocked(reason),
            "side_effects_executed": False,
            "plans": [],
        }
    waiting = sum(1 for plan in result["plans"] if plan["status"] == "waiting")
    next_action = (
        "使用返回的 plan_id 和 waiting 计划已有 resume_token 显式调用 chem_compute_research_continue;"
        "继续前仍需核对当前作业状态。"
        if waiting
        else "没有可直接继续的 waiting 计划;先查看计划状态或重新规划。"
    )
    return {
        "status": "ok",
        **result,
        "filters": {"status": status or "all", "limit": limit},
        "next_action": next_action,
        "side_effects_executed": False,
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def chem_compute_research_continue(arguments: JsonDict) -> JsonDict:
    from chem_compute_campaign.autonomous_orchestration import (
        AutonomousResearchRequest,
        AutonomousRunReceipt,
        AutonomousToolStep,
        continue_autonomous_research,
    )
    from chem_compute_campaign.workflow_recipe_registry import (
        get_default_workflow_recipe_registry,
        validate_recipe_inputs,
    )
    from chem_compute_ops.research_plan_store import ResearchPlanStore

    try:
        project_root = _research_project_root(arguments)
        store = ResearchPlanStore(project_root)
        plan_id = str(arguments.get("plan_id") or "")
        supplied_token = str(arguments.get("resume_token") or "")
        with store.execution_lock(plan_id):
            plan = store.read(plan_id)
            if plan is None:
                return _research_blocked("research_plan_missing")
            latest = plan.get("latest_receipt")
            if (
                not supplied_token
                or not isinstance(latest, dict)
                or latest.get("resume_token") != supplied_token
            ):
                return _research_blocked(
                    "research_resume_token_invalid", plan=_research_plan_view(plan)
                )
            previous = AutonomousRunReceipt.model_validate(latest)
            steps = [AutonomousToolStep.model_validate(step) for step in plan.get("steps") or []]
            _research_validate_step_scope(steps, project_root)
            recipe_id = plan.get("recipe_id")
            recipe_registry = get_default_workflow_recipe_registry()
            recipe_inputs = plan.get("recipe_inputs") or {}
            if not isinstance(recipe_inputs, dict):
                return _research_blocked("workflow_recipe_inputs_invalid")
            if recipe_id is not None:
                if not isinstance(recipe_id, str):
                    return _research_blocked("workflow_recipe_not_registered")
                recipe = recipe_registry.recipe(recipe_id, mode="execute")
                validate_recipe_inputs(recipe, recipe_inputs)
            request = AutonomousResearchRequest(
                research_question=str(
                    plan.get("research_question")
                    or plan.get("normalized_question")
                    or "Continue research plan"
                ),
                available_resources=dict(plan.get("resource_scope") or {}),
                steps=[] if recipe_id is not None else steps,
                execute_requested=False,
                recipe_id=recipe_id,
                recipe_inputs=recipe_inputs,
            )
            if recipe_id is not None:
                request = request.model_copy(update={"steps": steps})
            # Validate the full waiting receipt without performing an observation.
            checked = continue_autonomous_research(
                request,
                previous,
                lambda *_: {},
                recipe_registry=recipe_registry,
            )
            if checked.status != "waiting":
                checked_payload = checked.model_dump(mode="json")
                return {
                    **checked_payload,
                    **_research_blocked(
                        "research_receipt_not_resumable",
                        plan=_research_plan_view(plan),
                        receipt=checked_payload,
                    ),
                    "side_effects_executed": False,
                }
            if arguments.get("execute") is False:
                return {
                    **checked.model_dump(mode="json"),
                    "plan": _research_plan_view(plan),
                    "side_effects_executed": False,
                    "plan_persistence": {"status": "saved", "recoverable": True},
                }
            waiting_ids = previous.waiting_stages or (
                [previous.current_stage] if previous.current_stage else []
            )
            finished_ids = {step.step_id for step in previous.completed_steps} - set(waiting_ids)
            pending_steps = [step for step in steps if step.step_id not in finished_ids]
            redacted_ids = plan.get("redacted_step_ids")
            if (
                (not isinstance(redacted_ids, list) and plan.get("execution_context_redacted"))
                or any(step.step_id in (redacted_ids or []) for step in pending_steps)
                or _research_contains_redacted([step.arguments for step in pending_steps])
            ):
                return _research_blocked(
                    "research_execution_context_redacted", plan=_research_plan_view(plan)
                )
            request = request.model_copy(update={"execute_requested": True})
            return _run_persisted_research(store, plan, request, previous=previous)
    except (ValueError, OSError, TypeError) as exc:
        return {
            **_research_blocked(
                str(exc) if isinstance(exc, ValueError) else "research_plan_persistence_failed"
            ),
            "plan_persistence": _research_persistence_error(exc),
        }


def build_candidate_structure_rows(seed: JsonDict, *, remote_root: str) -> list[JsonDict]:
    seed_id = normalize_candidate_token(optional_string(seed.get("seed_id")) or "seed")
    engine = optional_string(seed.get("engine")) or "generic"
    task_family = optional_string(seed.get("task_family")) or "candidate"
    rationale = normalize_string_list(seed.get("selection_rationale"))
    base = {
        "engine": engine,
        "task_family": task_family,
        "source_seed_id": seed.get("seed_id") or seed_id,
        "parent_task_id": seed.get("parent_task_id"),
        "structure_source": seed.get("structure_source"),
        "selection_rationale": rationale,
    }
    family = task_family.lower()
    rows: list[JsonDict] = []
    if family in {"adsorption", "slab_adsorption"}:
        adsorbates = normalize_string_list(seed.get("adsorbates")) or ["adsorbate"]
        sites = normalize_string_list(seed.get("sites")) or ["site"]
        for adsorbate in adsorbates:
            for site in sites:
                task_id = "__".join(
                    [
                        seed_id,
                        normalize_candidate_token(adsorbate),
                        normalize_candidate_token(site),
                    ]
                )
                rows.append(
                    {
                        **base,
                        "task_id": task_id,
                        "adsorbate": adsorbate,
                        "site": site,
                        "workdir": candidate_workdir(remote_root, task_id),
                    }
                )
        return rows
    if family in {"fragment", "fragments"}:
        fragments = normalize_string_list(seed.get("fragments")) or ["fragment"]
        for fragment in fragments:
            task_id = "__".join([seed_id, normalize_candidate_token(fragment)])
            rows.append(
                {
                    **base,
                    "task_id": task_id,
                    "fragment": fragment,
                    "workdir": candidate_workdir(remote_root, task_id),
                }
            )
        return rows
    if family in {"scan", "relaxed_scan", "modredundant_scan"}:
        scan_values = seed.get("scan_values") or seed.get("values") or []
        if not scan_values:
            scan_values = [None]
        for index, value in enumerate(scan_values, start=1):
            task_id = "__".join([seed_id, f"scan_{index:03d}"])
            rows.append(
                {
                    **base,
                    "task_id": task_id,
                    "scan": {
                        "coordinate": seed.get("scan_coordinate") or seed.get("coordinate"),
                        "atoms": seed.get("atoms") or [],
                        "value": value,
                    },
                    "workdir": candidate_workdir(remote_root, task_id),
                }
            )
        return rows
    task_id = seed_id
    return [
        {
            **base,
            "task_id": task_id,
            "workdir": candidate_workdir(remote_root, task_id),
        }
    ]


def candidate_workdir(remote_root: str, task_id: str) -> str | None:
    if not remote_root:
        return None
    return f"{remote_root}/{task_id}"


def normalize_candidate_token(value: object) -> str:
    text = str(value or "").strip()
    text = re.sub(r"[^A-Za-z0-9_.-]+", "_", text)
    text = text.strip("_")
    return text or "candidate"


def normalize_string_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, Iterable):
        return [str(item) for item in value if str(item)]
    return [str(value)]


def chem_compute_recommend_engine_settings(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    workdir = str(arguments.get("workdir") or "")
    task_family = optional_string(arguments.get("task_family")) or "general"
    system_type = optional_string(arguments.get("system_type")) or "unspecified_system"
    method_profile = optional_string(arguments.get("method_profile"))
    search_plan = build_engine_recommendation_search_plan(
        engine=engine,
        task_family=task_family,
        system_type=system_type,
        method_profile=method_profile,
        evidence_mode=optional_string(arguments.get("evidence_mode")),
    )
    source_quality = evaluate_external_recommendation_evidence(
        engine=engine,
        task_family=task_family,
        external_results=arguments.get("external_evidence_results") or [],
    )
    boundary = engine_recommendation_boundary()
    base: JsonDict = {
        "tool": "chem_compute_recommend_engine_settings",
        "engine": engine,
        "workdir": workdir,
        "task_family": task_family,
        "system_type": system_type,
        "method_profile": method_profile,
        "evidence_mode": optional_string(arguments.get("evidence_mode"))
        or "search_plan_plus_caller_supplied_evidence",
        "evidence_search_plan": search_plan,
        "source_quality": source_quality,
        "evidence_fusion": build_recommendation_evidence_fusion(source_quality),
        "boundary": boundary,
        "side_effect_level": "P0_readonly",
        "can_apply_automatically": False,
        "can_promote_to_success": False,
        "warnings": [],
        "blockers": [],
    }
    if engine != "vasp":
        blocker = f"unsupported_engine_recommendation:{engine}"
        return {
            **base,
            "status": "BLOCK",
            "delegate_server": None,
            "delegate_tool": None,
            "recommendation_result": None,
            "blockers": [blocker],
            "warnings": [
                "evidence_search_plan_returned_without_engine_setting_recommendation",
            ],
        }

    delegated = chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": "vasp_recommend_task_settings",
            "arguments": vasp_recommendation_delegate_arguments(arguments),
        }
    )
    recommendation_result = dict(delegated.get("result") or {})
    delegate_status = str(
        recommendation_result.get("status")
        or delegated.get("result_status")
        or delegated.get("status")
        or "failed"
    )
    blockers = list(recommendation_result.get("blockers") or [])
    warnings = list(recommendation_result.get("warnings") or [])
    if delegated.get("call_status") != "ok":
        blockers.append("delegate_tool_invocation_failed")
    if source_quality.get("status") == "WARN":
        warnings.append("external_evidence_contains_rejected_parameter_sources")
    if source_quality.get("status") == "BLOCK":
        blockers.append("external_parameter_evidence_unavailable")
    status = (
        "BLOCK"
        if blockers or delegate_status.lower() in {"block", "blocked", "error", "failed"}
        else "REVIEW"
    )
    return {
        **base,
        "status": status,
        "delegate_server": "vasp",
        "delegate_tool": "vasp_recommend_task_settings",
        "router_delegate": {
            "status": delegated.get("status"),
            "call_status": delegated.get("call_status"),
            "result_status": delegated.get("result_status"),
            "server": delegated.get("server"),
            "requested_tool": delegated.get("requested_tool"),
            "canonical_tool": delegated.get("canonical_tool"),
            "error": delegated.get("error"),
        },
        "recommendation_result": recommendation_result,
        "warnings": sorted(set(warnings)),
        "blockers": sorted(set(blockers)),
    }


def normalize_engine_name(value: object) -> str:
    text = str(value or "").strip().lower().replace("_", "-")
    aliases = {
        "g16": "gaussian",
        "gauss": "gaussian",
        "gaussian16": "gaussian",
        "mlip": "ml",
        "ml_train": "ml",
        "md_engine": "md",
        "quantum-espresso": "quantum_espresso",
        "qe": "quantum_espresso",
    }
    return aliases.get(text, text.replace("-", "_")) or "unknown"


def build_engine_recommendation_search_plan(
    *,
    engine: str,
    task_family: str,
    system_type: str,
    method_profile: str | None,
    evidence_mode: str | None,
) -> JsonDict:
    provider_candidates = [
        "codex_web_search",
        "firecrawl_page_extraction",
        "crossref_metadata",
        "openalex_metadata",
        "semantic_scholar_metadata",
        "official_software_documentation",
        "unpaywall_open_access_route",
    ]
    query_bits = [engine.upper(), task_family.replace("_", " "), system_type.replace("_", " ")]
    if method_profile:
        query_bits.append(method_profile.replace("_", " "))
    base_query = " ".join(bit for bit in query_bits if bit)
    if engine == "vasp":
        search_queries = [
            {
                "provider": "codex_web_search",
                "query": f"{base_query} official documentation POSCAR Selective dynamics INCAR KPOINTS",
                "purpose": "find authoritative method and parameter documentation",
            },
            {
                "provider": "firecrawl_page_extraction",
                "query": "https://www.vasp.at/wiki/index.php/POSCAR and related INCAR/KPOINTS pages",
                "purpose": "extract official VASP documentation when snippets are insufficient",
            },
            {
                "provider": "crossref_metadata",
                "query": f"{base_query} slab adsorption relaxation VASP method parameters",
                "purpose": "normalize primary or methods-paper metadata",
            },
            {
                "provider": "openalex_metadata",
                "query": f"{base_query} computational method VASP slab adsorbate",
                "purpose": "cross-check bibliographic records and source type",
            },
            {
                "provider": "semantic_scholar_metadata",
                "query": f"{base_query} VASP relaxation selective dynamics",
                "purpose": "find methods papers and citation context",
            },
        ]
    else:
        search_queries = [
            {
                "provider": "codex_web_search",
                "query": f"{base_query} official documentation method parameters",
                "purpose": "discover authoritative engine setting documentation",
            },
            {
                "provider": "crossref_metadata",
                "query": f"{base_query} method parameters computational chemistry",
                "purpose": "normalize primary or methods-paper metadata",
            },
            {
                "provider": "openalex_metadata",
                "query": f"{base_query} computational method settings",
                "purpose": "cross-check source type and bibliographic metadata",
            },
            {
                "provider": "semantic_scholar_metadata",
                "query": f"{base_query} calculation settings validation",
                "purpose": "find methods papers and related evidence",
            },
        ]
    return {
        "query_intent": "parameter_and_method_evidence",
        "evidence_mode": evidence_mode or "hybrid_external_search_ready",
        "provider_candidates": provider_candidates,
        "providers": provider_candidates,
        "search_queries": search_queries,
        "requires_external_evidence_results": True,
        "external_evidence_results_schema": {
            "required": ["source_ref", "source_type"],
            "recommended": ["title", "url", "doi", "provider", "evidence_role", "supports"],
        },
        "evidence_policy": {
            "accepted_parameter_source_types": [
                "official-documentation",
                "methods-paper",
                "journal-article",
                "dataset",
                "official-standard",
                "preprint",
            ],
            "background_only_source_types": [
                "review",
                "editorial",
                "comment",
                "news",
                "news-item",
                "news & views",
                "magazine",
            ],
            "requires_method_or_parameter_evidence": True,
            "search_hit_is_not_evidence": True,
        },
        "source_access_boundary": (
            "Codex/web/Firecrawl/scholarly-provider tools run outside this MCP process; "
            "feed verified results back through external_evidence_results."
        ),
    }


def evaluate_external_recommendation_evidence(
    *,
    engine: str,
    task_family: str,
    external_results: object,
) -> JsonDict:
    candidates = normalize_external_evidence_results(external_results)
    if not candidates:
        return {
            "status": "PENDING_EXTERNAL_EVIDENCE",
            "raw_gate_status": None,
            "gate_backend": "none",
            "accepted_source_refs": [],
            "rejected_source_refs": [],
            "background_only_source_refs": [],
            "method_evidence_source_refs": [],
            "parameter_evidence_source_refs": [],
            "quality_flags": ["external_evidence_not_supplied"],
            "normalized_sources": [],
            "no_claim_boundary": True,
        }
    route_id = f"recommendation.{engine}.{normalize_candidate_token(task_family)}"
    try:
        from chem_compute_lit import build_source_route_package, evaluate_source_quality_gate

        route_package = build_source_route_package(
            {
                "route_id": route_id,
                "research_question_ref": "mcp.recommend_engine_settings",
                "query_intent": "parameter_and_method_evidence",
                "provider_candidates": [
                    "codex_web_search",
                    "firecrawl_page_extraction",
                    "crossref_metadata",
                    "openalex_metadata",
                    "semantic_scholar_metadata",
                ],
                "source_candidates": candidates,
                "tool_capability_refs": ["chem_compute_recommend_engine_settings"],
            }
        )
        gate = evaluate_source_quality_gate({"route_package": route_package})
        gate_payload = gate.model_dump()
        gate_backend = "chem_compute_lit.source_quality"
    except Exception as exc:  # pragma: no cover - defensive fallback for installed-tool drift.
        gate_payload = fallback_source_quality_gate(route_id=route_id, candidates=candidates)
        gate_payload["fallback_error"] = str(exc)
        gate_backend = "local_fallback"
    parameter_refs = list(gate_payload.get("parameter_evidence_source_refs") or [])
    rejected_refs = list(gate_payload.get("rejected_source_refs") or [])
    if parameter_refs and rejected_refs:
        status = "WARN"
    elif parameter_refs:
        status = "PASS"
    else:
        status = "BLOCK"
    return {
        "status": status,
        "raw_gate_status": gate_payload.get("status"),
        "gate_backend": gate_backend,
        "accepted_source_refs": list(gate_payload.get("accepted_source_refs") or []),
        "rejected_source_refs": rejected_refs,
        "background_only_source_refs": list(gate_payload.get("background_only_source_refs") or []),
        "method_evidence_source_refs": list(gate_payload.get("method_evidence_source_refs") or []),
        "parameter_evidence_source_refs": parameter_refs,
        "quality_flags": list(gate_payload.get("quality_flags") or []),
        "normalized_sources": candidates,
        "no_claim_boundary": True,
    }


def normalize_external_evidence_results(external_results: object) -> list[JsonDict]:
    if not isinstance(external_results, list):
        return []
    candidates: list[JsonDict] = []
    for index, item in enumerate(external_results, start=1):
        if not isinstance(item, dict):
            continue
        source_ref = (
            optional_string(
                item.get("source_ref") or item.get("source_id") or item.get("id") or item.get("url")
            )
            or f"external-source-{index}"
        )
        source_type = normalize_source_type(item.get("source_type") or item.get("type"))
        evidence_role = normalize_evidence_role(item.get("evidence_role") or item.get("role"))
        candidate: JsonDict = {
            "source_ref": source_ref,
            "source_type": source_type,
            "evidence_role": evidence_role,
        }
        for key in ["title", "url", "doi", "provider", "supports", "retrieved_at", "notes"]:
            if key in item:
                candidate[key] = item[key]
        candidates.append(candidate)
    return candidates


def normalize_source_type(value: object) -> str:
    text = str(value or "unknown").strip().lower().replace("_", "-")
    aliases = {
        "official-docs": "official-documentation",
        "official-document": "official-documentation",
        "documentation": "official-documentation",
        "method-paper": "methods-paper",
        "paper": "journal-article",
        "article": "journal-article",
        "journal_article": "journal-article",
    }
    return aliases.get(text, text or "unknown")


def normalize_evidence_role(value: object) -> str:
    text = str(value or "background").strip().lower().replace("_", "-")
    if text in {"parameter", "method", "background"}:
        return text
    return "background"


def fallback_source_quality_gate(*, route_id: str, candidates: list[JsonDict]) -> JsonDict:
    background_types = {
        "editorial",
        "comment",
        "news",
        "news-item",
        "news & views",
        "review",
        "magazine",
    }
    parameter_types = {
        "journal-article",
        "methods-paper",
        "official-documentation",
        "official-standard",
        "dataset",
        "preprint",
    }
    accepted: list[str] = []
    rejected: list[str] = []
    background: list[str] = []
    method: list[str] = []
    parameter: list[str] = []
    for candidate in candidates:
        source_ref = str(candidate["source_ref"])
        source_type = str(candidate["source_type"])
        role = str(candidate.get("evidence_role") or "background")
        if source_type in background_types:
            background.append(source_ref)
            if role in {"method", "parameter"}:
                rejected.append(source_ref)
            continue
        accepted.append(source_ref)
        if role == "method":
            method.append(source_ref)
        if role == "parameter" and source_type in parameter_types:
            parameter.append(source_ref)
    flags: list[str] = []
    if rejected and background:
        flags.append("background_only_parameter_source_rejected")
    flags.append("parameter_evidence_available" if parameter else "parameter_evidence_gap")
    return {
        "gate_id": f"source-quality.{route_id}",
        "route_package_ref": route_id,
        "status": "blocked" if "parameter_evidence_gap" in flags or rejected else "pass",
        "accepted_source_refs": accepted,
        "rejected_source_refs": rejected,
        "background_only_source_refs": background,
        "method_evidence_source_refs": method,
        "parameter_evidence_source_refs": parameter,
        "quality_flags": flags,
    }


def build_recommendation_evidence_fusion(source_quality: JsonDict) -> JsonDict:
    accepted_parameter_refs = list(source_quality.get("parameter_evidence_source_refs") or [])
    accepted_method_refs = list(source_quality.get("method_evidence_source_refs") or [])
    rejected_refs = list(source_quality.get("rejected_source_refs") or [])
    return {
        "mode": "external_evidence_quality_gate_plus_engine_delegate",
        "accepted_external_parameter_evidence_count": len(accepted_parameter_refs),
        "accepted_external_method_evidence_count": len(accepted_method_refs),
        "rejected_external_evidence_count": len(rejected_refs),
        "accepted_external_parameter_evidence_refs": accepted_parameter_refs,
        "accepted_external_method_evidence_refs": accepted_method_refs,
        "rejected_external_evidence_refs": rejected_refs,
        "engine_delegate_evidence_is_review_guidance_only": True,
    }


def vasp_recommendation_delegate_arguments(arguments: JsonDict) -> JsonDict:
    allowed_keys = {
        "workdir",
        "backend",
        "target",
        "task_family",
        "system_type",
        "structure_path",
        "method_profile",
        "surface_axis",
        "adsorbate_indices",
        "slab_indices",
        "fixed_layer_count",
        "evidence_mode",
        "remote_fixture_mode",
        "remote_max_file_bytes",
    }
    return {
        key: value for key, value in arguments.items() if key in allowed_keys and value is not None
    }


def engine_recommendation_boundary() -> JsonDict:
    return {
        "mcp_invokes_host_web_search": False,
        "host_tools_must_feed_external_evidence_results": True,
        "writes_files": False,
        "submits_jobs": False,
        "final_scientific_acceptance": False,
        "forbidden_outputs": [
            "ResearchDecisionPackage",
            "MethodDecision",
            "ParameterDecisionSet",
            "final_engine_input",
            "RunHandle",
            "remote_submit_receipt",
            "accepted_claim",
            "scientific_conclusion",
            "capability_promoted",
            "final_success",
        ],
    }


def chem_compute_text_input_hygiene(arguments: JsonDict) -> JsonDict:
    mode = optional_string(arguments.get("mode")) or "preflight"
    if mode not in {"preflight", "submit"}:
        return {
            "status": "failed",
            "failure_class": "invalid_mode",
            "mode": mode,
            "allowed_modes": ["preflight", "submit"],
            "can_promote_to_success": False,
        }
    backend = str(arguments.get("backend") or "local").lower()
    policy = TextHygienePolicy(
        max_file_bytes=int(arguments.get("max_file_bytes") or 16 * 1024 * 1024),
        preflight_issue_status=optional_string(arguments.get("preflight_issue_status")) or "BLOCK",
        treat_potcar_as_text_input=bool(arguments.get("treat_potcar_as_text_input")),
    )
    if backend in {"remote", "ssh", "slurm", "remote-slurm", "remote_slurm"}:
        return chem_compute_remote_text_input_hygiene(
            arguments,
            mode=mode,
            policy=policy,
        )
    workdir = Path(str(arguments["workdir"]))
    result = (
        scan_text_inputs_in_workdir(workdir, policy=policy)
        if mode == "preflight"
        else normalize_text_inputs_in_workdir(workdir, mode="submit", policy=policy)
    )
    payload = result.to_dict()
    payload["can_promote_to_success"] = False
    return payload


def chem_compute_remote_text_input_hygiene(
    arguments: JsonDict,
    *,
    mode: str,
    policy: TextHygienePolicy,
) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    workdir = str(arguments["workdir"])
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    side_effect_level = "P3_remote_read" if mode == "preflight" else "P4_remote_file_write"
    remote_command = build_remote_text_input_hygiene_command(
        workdir=workdir,
        mode=mode,
        policy=policy,
    )
    if bool(arguments.get("dry_run")):
        return {
            "status": "dry_run",
            "backend": "remote",
            "target": target,
            "workdir": workdir,
            "mode": mode,
            "side_effect_level": side_effect_level,
            "command_preview": [local_command_path("ssh"), target, remote_command],
            "can_promote_to_success": False,
        }

    execution = run_remote_process(
        target=target,
        remote_command=remote_command,
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="chem-text-input-hygiene",
        side_effect_level=side_effect_level,
    )
    if execution.get("status") != "completed":
        return {
            "status": "failed",
            "failure_class": "remote_text_hygiene_failed",
            "backend": "remote",
            "target": target,
            "workdir": workdir,
            "mode": mode,
            "execution": execution,
            "can_promote_to_success": False,
        }
    try:
        payload = json.loads(str(execution.get("stdout") or "{}").strip())
    except json.JSONDecodeError:
        return {
            "status": "failed",
            "failure_class": "remote_text_hygiene_json_parse_failed",
            "backend": "remote",
            "target": target,
            "workdir": workdir,
            "mode": mode,
            "execution": execution,
            "can_promote_to_success": False,
        }
    payload["backend"] = "remote"
    payload["target"] = target
    payload["side_effect_level"] = side_effect_level
    payload["execution"] = {
        "status": execution.get("status"),
        "exit_code": execution.get("exit_code"),
        "duration_seconds": execution.get("duration_seconds"),
    }
    payload["can_promote_to_success"] = False
    return payload


def build_remote_text_input_hygiene_command(
    *,
    workdir: str,
    mode: str,
    policy: TextHygienePolicy,
) -> str:
    script = remote_text_input_hygiene_python_script(policy)
    env = " ".join(
        [
            f"CHEM_TEXT_HYGIENE_WORKDIR={quote_linux(workdir)}",
            f"CHEM_TEXT_HYGIENE_MODE={quote_linux(mode)}",
        ]
    )
    return f"{env} python3 - <<'PY'\n{script}\nPY"


def remote_text_input_hygiene_python_script(policy: TextHygienePolicy) -> str:
    return f"""
import json
import os
from datetime import datetime, timezone

TEXT_INPUT_NAMES = set({json.dumps(sorted(TEXT_INPUT_NAMES))})
TEXT_INPUT_SUFFIXES = set({json.dumps(sorted(TEXT_INPUT_SUFFIXES))})
RESULT_OR_BINARY_NAMES = set({json.dumps(sorted(RESULT_OR_BINARY_NAMES))})
RESULT_OR_BINARY_SUFFIXES = set({json.dumps(sorted(RESULT_OR_BINARY_SUFFIXES))})
UTF8_BOM = {UTF8_BOM!r}
MAX_FILE_BYTES = {int(policy.max_file_bytes)}
PREFLIGHT_ISSUE_STATUS = {policy.preflight_issue_status!r}
TREAT_POTCAR_AS_TEXT_INPUT = {bool(policy.treat_potcar_as_text_input)!r}


def utc_timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def role_for(path):
    name = os.path.basename(path)
    suffix = os.path.splitext(name)[1].lower()
    if name in RESULT_OR_BINARY_NAMES or suffix in RESULT_OR_BINARY_SUFFIXES:
        return None
    if name == "POTCAR" and not TREAT_POTCAR_AS_TEXT_INPUT:
        return None
    if name in {{"INCAR", "KPOINTS", "POSCAR"}}:
        return "vasp:" + name.lower()
    if name == "POTCAR":
        return "vasp:potcar_text_input"
    if suffix in {{".gjf", ".com"}}:
        return "gaussian:input"
    if suffix == ".inp":
        return "generic_quantum:input"
    if suffix == ".in":
        return "qe_or_lammps:input"
    if suffix in {{".sh", ".sbatch", ".pbs"}}:
        return "scheduler:script"
    if name in {{"control", "input"}}:
        return "xtb_crest:text_input"
    if suffix == ".data":
        return "lammps:data"
    if suffix in {{".mdp", ".ndx", ".top", ".itp"}}:
        return "gromacs:text_input"
    if suffix in {{".json", ".yaml", ".yml", ".csv", ".md", ".txt"}}:
        return "metadata:text"
    if suffix in TEXT_INPUT_SUFFIXES or name in TEXT_INPUT_NAMES:
        return "generic:text_input"
    return None


def is_probably_binary(data):
    if b"\\x00" in data:
        return True
    if not data:
        return False
    sample = data[:4096]
    control_bytes = sum(1 for byte in sample if byte < 9 or 14 <= byte < 32)
    return control_bytes / min(len(data), 4096) > 0.05


def findings_for(path, role, data):
    name = os.path.basename(path)
    findings = []
    if data.startswith(UTF8_BOM):
        findings.append({{
            "file_name": name,
            "path": path,
            "role": role,
            "issue": "utf8_bom",
            "severity": PREFLIGHT_ISSUE_STATUS,
            "action": "remove_utf8_bom",
        }})
    if b"\\r\\n" in data or b"\\r" in data.replace(b"\\r\\n", b""):
        findings.append({{
            "file_name": name,
            "path": path,
            "role": role,
            "issue": "crlf",
            "severity": PREFLIGHT_ISSUE_STATUS,
            "action": "normalize_lf",
        }})
    try:
        data[len(UTF8_BOM) if data.startswith(UTF8_BOM) else 0:].decode("utf-8")
    except UnicodeDecodeError:
        findings.append({{
            "file_name": name,
            "path": path,
            "role": role,
            "issue": "utf8_decode_error",
            "severity": PREFLIGHT_ISSUE_STATUS,
            "action": "manual_review",
        }})
    return findings


def normalize_bytes(path, role, data, file_findings):
    rewritten = data
    records = []
    timestamp = utc_timestamp()
    issues = {{finding["issue"] for finding in file_findings}}
    if "utf8_bom" in issues:
        rewritten = rewritten.removeprefix(UTF8_BOM)
        records.append({{
            "file_name": os.path.basename(path),
            "path": path,
            "role": role,
            "issue": "utf8_bom",
            "action": "removed_utf8_bom",
            "timestamp_utc": timestamp,
        }})
    if "crlf" in issues:
        rewritten = rewritten.replace(b"\\r\\n", b"\\n").replace(b"\\r", b"\\n")
        records.append({{
            "file_name": os.path.basename(path),
            "path": path,
            "role": role,
            "issue": "crlf",
            "action": "normalized_lf",
            "timestamp_utc": timestamp,
        }})
    return rewritten, records


def main():
    workdir = os.path.abspath(os.environ["CHEM_TEXT_HYGIENE_WORKDIR"])
    mode = os.environ.get("CHEM_TEXT_HYGIENE_MODE", "preflight")
    scanned = []
    skipped = []
    findings = []
    provenance = []
    if not os.path.isdir(workdir):
        print(json.dumps({{
            "status": "failed",
            "failure_class": "workdir_not_found",
            "workdir": workdir,
            "mode": mode,
            "scanned_files": [],
            "skipped_files": [],
            "findings": [],
            "provenance": [],
        }}))
        return
    for name in sorted(os.listdir(workdir)):
        path = os.path.join(workdir, name)
        if not os.path.isfile(path):
            continue
        role = role_for(path)
        if role is None:
            continue
        size = os.path.getsize(path)
        if size > MAX_FILE_BYTES:
            skipped.append({{"path": path, "reason": "file_too_large"}})
            continue
        with open(path, "rb") as handle:
            data = handle.read()
        if is_probably_binary(data):
            skipped.append({{"path": path, "reason": "binary_file"}})
            continue
        scanned.append(path)
        file_findings = findings_for(path, role, data)
        findings.extend(file_findings)
        if mode == "submit" and file_findings:
            rewritten, records = normalize_bytes(path, role, data, file_findings)
            if rewritten != data:
                with open(path, "wb") as handle:
                    handle.write(rewritten)
            provenance.extend(records)
    if mode == "submit":
        status = PREFLIGHT_ISSUE_STATUS if any(
            finding["action"] == "manual_review" for finding in findings
        ) else "ok"
    else:
        status = PREFLIGHT_ISSUE_STATUS if findings else "ok"
    print(json.dumps({{
        "status": status,
        "workdir": workdir,
        "mode": mode,
        "scanned_files": scanned,
        "skipped_files": skipped,
        "findings": findings,
        "provenance": provenance,
    }}))


main()
""".strip()


def relative_path_or_name(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def chem_compute_side_effect_policy(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "levels": {
            "P0_readonly": {"writes": False, "remote": False, "requires_authorization": False},
            "P2_local_file_write": {
                "writes": True,
                "remote": False,
                "requires_authorization": False,
            },
            "P3_remote_read": {"writes": False, "remote": True, "requires_authorization": False},
            "P4_remote_file_write": {
                "writes": True,
                "remote": True,
                "requires_authorization": True,
            },
            "P5_remote_scheduler_write": {
                "writes": True,
                "remote": True,
                "requires_authorization": True,
            },
            "P6_destructive": {"writes": True, "remote": True, "requires_authorization": True},
        },
        "can_promote_to_success": False,
    }


def load_server_module_tools(server: str) -> list[ToolSpec]:
    return list(load_server_module(server).tools())


def load_server_module(server: str) -> Any:
    module_name = SERVER_MODULES.get(server, server.replace("-", "_"))
    module_path = first_existing_path(
        [
            RUNTIME_ROOT / "servers" / f"{module_name}.py",
            PROJECT_ROOT / "tools" / "mcp" / "servers" / f"{module_name}.py",
        ]
    )
    shared_path = first_existing_path(
        [
            RUNTIME_ROOT / "chem_mcp_shared.py",
            PROJECT_ROOT / "tools" / "mcp" / "chem_mcp_shared.py",
        ]
    )
    if "chem_mcp_shared" not in sys.modules:
        shared_spec = importlib.util.spec_from_file_location("chem_mcp_shared", shared_path)
        if shared_spec is None or shared_spec.loader is None:
            raise RuntimeError(f"cannot load shared MCP module from {shared_path}")
        shared_module = importlib.util.module_from_spec(shared_spec)
        sys.modules[shared_spec.name] = shared_module
        shared_spec.loader.exec_module(shared_module)
    invalidate_domain_module_cache(server)
    spec = importlib.util.spec_from_file_location(f"chem_compute_mcp_{module_name}", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load MCP server module from {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def invalidate_domain_module_cache(server: str) -> None:
    # Only drop the MCP server wrapper modules. Evicting the domain packages
    # (chem_compute_vasp / chem_compute_gaussian) would create a second copy of
    # every class, so objects built before the reload fail identity/isinstance
    # checks against the new classes.
    prefixes = ["chem_compute_mcp_"]
    if server == "remote-cluster":
        prefixes.extend(["servers.remote_cluster", "chem_compute_mcp_remote_cluster"])
    for name in list(sys.modules):
        if any(name == prefix or name.startswith(prefix + ".") for prefix in prefixes):
            sys.modules.pop(name, None)


def vasp_remote_cluster_proxy_tools() -> list[ToolSpec]:
    specs = {
        tool.name: tool
        for tool in load_server_module_tools("vasp")
        if tool.name in VASP_REMOTE_CLUSTER_PROXY_TOOLS
    }
    if "submit_canonical_vasp_task" in specs:
        specs["remote_submit_canonical_vasp_task"] = specs["submit_canonical_vasp_task"]
    missing = VASP_REMOTE_CLUSTER_PROXY_TOOLS - set(specs)
    if missing:
        raise RuntimeError(f"missing VASP proxy tool specs: {sorted(missing)}")
    return [
        ToolSpec(
            name=name,
            description=(
                "Compatibility entry exposed by chem-remote-cluster for stable remote "
                f"VASP orchestration discovery; delegates to chem-vasp. {specs[name].description}"
            ),
            input_schema=specs[name].input_schema,
            handler=specs[name].handler,
            output_schema=specs[name].output_schema,
            annotations=specs[name].annotations,
            examples=specs[name].examples,
        )
        for name in sorted(VASP_REMOTE_CLUSTER_PROXY_TOOLS)
    ]


def get_remote_cluster_handlers() -> Any:
    global _REMOTE_CLUSTER_HANDLERS
    _REMOTE_CLUSTER_HANDLERS = load_server_module("remote-cluster")
    return _REMOTE_CLUSTER_HANDLERS


def remote_cluster_tool_handler(name: str) -> ToolHandler:
    def _handler(arguments: JsonDict) -> Any:
        return getattr(get_remote_cluster_handlers(), name)(arguments)

    return _handler


REMOTE_BACKEND_SELECTOR_TOOLS = {
    "remote_project_tree",
    "remote_vasp_progress",
    "remote_task_path_audit",
    "remote_task_materialize_dirs",
    "remote_stage_vasp_input_bundle",
    "remote_submit_short_smoke_job",
    "remote_tail_scheduler_logs",
    "remote_submit_gaussian_slurm",
    "remote_submit_gaussian_pbs",
    "remote_gaussian_tail_log",
    "remote_collect_vasp_artifacts",
}
REMOTE_SUBMIT_BACKEND_ALIASES = {
    "remote-slurm",
    "remote_slurm",
    "scheduler",
    "slurm",
    "ssh",
}


def remote_cluster_backend_contract(specs: list[ToolSpec]) -> list[ToolSpec]:
    contracted: list[ToolSpec] = []
    for spec in specs:
        properties = spec.input_schema.get("properties")
        if (
            spec.name not in REMOTE_BACKEND_SELECTOR_TOOLS
            or not isinstance(properties, dict)
            or "backend" not in properties
        ):
            contracted.append(spec)
            continue
        schema = dict(spec.input_schema)
        schema_properties = dict(properties)
        backend_schema = dict(schema_properties["backend"])
        backend_schema["enum"] = ["local", "remote"]
        schema_properties["backend"] = backend_schema
        schema["properties"] = schema_properties
        handler = spec.handler

        def strict_handler(arguments: JsonDict, *, selected_handler: ToolHandler = handler):
            if "backend" in arguments and arguments.get("backend") not in {"local", "remote"}:
                return {
                    "status": "BLOCK",
                    "failure_class": "backend_invalid",
                    "blockers": ["backend_must_be_local_or_remote"],
                    "backend": (
                        arguments.get("backend")
                        if isinstance(arguments.get("backend"), str)
                        else None
                    ),
                    "side_effects_executed": False,
                    "can_promote_to_success": False,
                }
            return selected_handler(arguments)

        contracted.append(
            ToolSpec(
                name=spec.name,
                description=spec.description,
                input_schema=schema,
                handler=strict_handler,
                output_schema=spec.output_schema,
                annotations=spec.annotations,
                examples=spec.examples,
            )
        )
    return contracted


def object_schema(properties: JsonDict, required: list[str] | None = None) -> JsonDict:
    return {
        "type": "object",
        "properties": properties,
        "required": required or [],
        "additionalProperties": False,
    }


def _validate_remote_collection_source_attestation_argument(
    value: object,
) -> tuple[RemoteCollectionSourceAttestationV1 | None, JsonDict | None]:
    """Validate an optional envelope without granting source trust."""

    if value is None:
        return None, None
    if not isinstance(value, dict):
        return None, {
            "status": "BLOCK",
            "blockers": ["source_attestation_invalid"],
            "source_issuance_authenticated": False,
        }
    try:
        schema = remote_collection_source_attestation_schema()
        jsonschema.Draft202012Validator(schema).validate(value)
        checked = RemoteCollectionSourceAttestationV1.model_validate(value)
    except (ValidationError, jsonschema.ValidationError):
        return None, {
            "status": "BLOCK",
            "blockers": ["source_attestation_invalid"],
            "source_issuance_authenticated": False,
        }
    return checked, None


def _nested_collection_source_attestations(value: object) -> list[object]:
    if isinstance(value, dict):
        found: list[object] = []
        for key, nested_value in value.items():
            if key == "source_attestation":
                found.append(nested_value)
            else:
                found.extend(_nested_collection_source_attestations(nested_value))
        return found
    if isinstance(value, list):
        return [
            item
            for nested_value in value
            for item in _nested_collection_source_attestations(nested_value)
        ]
    return []


def remote_collection_source_attestation_schema() -> JsonDict:
    """Return the attestation schema with every nested object closed."""

    schema = RemoteCollectionSourceAttestationV1.model_json_schema()
    schema["description"] = (
        "Strict externally issued source proof. The current collection router has no trusted "
        "issuer verifier configured and will fail closed when this value is supplied."
    )
    schema["$defs"]["DomainRef"]["additionalProperties"] = False
    return schema


def passthrough_object_schema(properties: JsonDict, required: list[str] | None = None) -> JsonDict:
    return {
        "type": "object",
        "properties": properties,
        "required": required or [],
        "additionalProperties": True,
    }


def gaussian_submit_resources_schema() -> JsonDict:
    return {
        "type": "object",
        "properties": {
            "nodes": {"type": "integer", "minimum": 1},
            "ntasks": {"type": "integer", "minimum": 1},
            "cpus_per_task": {"type": "integer", "minimum": 1},
            "cpus": {"type": "integer", "minimum": 1},
            "nprocshared": {"type": "integer", "minimum": 1},
            "slurm_allocated_cpus": {"type": "integer", "minimum": 1},
            "gaussian_nprocshared": {"type": "integer", "minimum": 1},
            "mem": {"type": "string"},
            "memory": {"type": "string"},
            "mem_per_cpu": {"type": "string"},
            "walltime": {"type": "string"},
            "time": {"type": "string"},
            "partition": {"type": "string"},
            "nodelist": {"type": "string"},
            "node": {"type": "string"},
            "req_node_list": {"type": "string"},
            "exclusive": {"type": "boolean"},
            "account": {"type": "string"},
            "qos": {"type": "string"},
            "constraint": {"type": "string"},
            "reservation": {"type": "string"},
            "dependency": {"type": "string"},
            "gres": {"type": "string"},
            "licenses": {"type": "string"},
            "mail_user": {"type": "string"},
            "mail_type": {"type": "string"},
            "export": {"type": "string"},
            "nice": {"type": "integer"},
            "comment": {"type": "string"},
            "output": {"type": "string"},
            "error": {"type": "string"},
        },
        "additionalProperties": True,
    }


def design_kb_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="design_kb_refresh_doc_index",
            description="Regenerate DOC_INDEX.yaml from the current desktop design document tree.",
            input_schema=object_schema(
                {
                    "docs_root": {"type": "string"},
                }
            ),
            handler=design_kb_refresh_doc_index,
        ),
        ToolSpec(
            name="design_kb_refresh",
            description="Regenerate DOC_INDEX.yaml and optionally rebuild the SQLite vector index.",
            input_schema=object_schema(
                {
                    "docs_root": {"type": "string"},
                    "db": {"type": "string"},
                    "provider": {"type": "string"},
                    "model": {"type": "string"},
                    "include_large_raw": {"type": "boolean"},
                    "max_chunks": {"type": "integer", "minimum": 1},
                    "rebuild_vector_index": {"type": "boolean"},
                    "full_rebuild": {"type": "boolean"},
                }
            ),
            handler=design_kb_refresh,
        ),
        ToolSpec(
            name="design_kb_verify",
            description="Verify the ChemCompute desktop design KB index health and metadata.",
            input_schema=object_schema(
                {
                    "docs_root": {"type": "string"},
                    "db": {"type": "string"},
                    "provider": {"type": "string"},
                    "model": {"type": "string"},
                }
            ),
            handler=design_kb_verify,
        ),
        ToolSpec(
            name="design_kb_query",
            description="Query the design KB and return ranked original-document pointers.",
            input_schema=object_schema(
                {
                    "query": {"type": "string"},
                    "top_k": {"type": "integer", "minimum": 1, "maximum": 30},
                    "db": {"type": "string"},
                    "provider": {"type": "string"},
                    "model": {"type": "string"},
                    "owner": {"type": "string"},
                    "slice_id": {"type": "string"},
                    "capability_id": {"type": "string"},
                    "query_mode": {"type": "string", "enum": ["lexical", "semantic"]},
                },
                required=["query"],
            ),
            handler=design_kb_query,
        ),
        ToolSpec(
            name="design_kb_slice_gate",
            description="Run the pre-development retrieval gate for one implementation slice.",
            input_schema=object_schema(
                {
                    "slice_id": {"type": "string"},
                    "top_k": {"type": "integer", "minimum": 1, "maximum": 20},
                    "db": {"type": "string"},
                    "provider": {"type": "string"},
                    "model": {"type": "string"},
                    "query_mode": {"type": "string", "enum": ["lexical", "semantic"]},
                },
                required=["slice_id"],
            ),
            handler=design_kb_slice_gate,
        ),
        ToolSpec(
            name="design_kb_read_doc",
            description="Read a bounded slice of an original design document by returned path.",
            input_schema=object_schema(
                {
                    "path": {"type": "string"},
                    "docs_root": {"type": "string"},
                    "start_line": {"type": "integer", "minimum": 1},
                    "max_lines": {"type": "integer", "minimum": 1, "maximum": 500},
                    "max_chars": {"type": "integer", "minimum": 100, "maximum": 50000},
                },
                required=["path"],
            ),
            handler=design_kb_read_doc,
        ),
    ]


def load_design_kb_module() -> Any:
    path = first_existing_path(
        [
            RUNTIME_ROOT / "design_kb.py",
            PROJECT_ROOT / "tools" / "design_kb.py",
        ]
    )
    spec = importlib.util.spec_from_file_location("chem_compute_design_kb_runtime", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load design KB module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def design_kb_verify(arguments: JsonDict) -> JsonDict:
    module = load_design_kb_module()
    try:
        return module.verify_design_kb(
            docs_root=Path(str(arguments.get("docs_root") or DEFAULT_DESIGN_ROOT)),
            db_path=Path(str(arguments.get("db") or DEFAULT_DESIGN_DB)),
            expected_provider=str(arguments.get("provider") or DEFAULT_PROVIDER),
            expected_model=str(arguments.get("model") or DEFAULT_MODEL),
        )
    except sqlite3.DatabaseError as exc:
        return {
            "status": "failed",
            "error_type": "sqlite_database_error",
            "error": str(exc),
            "db": str(arguments.get("db") or DEFAULT_DESIGN_DB),
        }


def design_kb_refresh_doc_index(arguments: JsonDict) -> JsonDict:
    module = load_design_kb_module()
    summary = module.refresh_doc_index(
        docs_root=Path(str(arguments.get("docs_root") or DEFAULT_DESIGN_ROOT))
    )
    summary["status"] = "ok"
    summary["boundary"] = "DOC_INDEX refresh updates developer retrieval metadata only"
    return summary


def design_kb_refresh(arguments: JsonDict) -> JsonDict:
    module = load_design_kb_module()
    docs_root = Path(str(arguments.get("docs_root") or DEFAULT_DESIGN_ROOT))
    db_path = Path(str(arguments.get("db") or DEFAULT_DESIGN_DB))
    doc_index_summary = module.refresh_doc_index(docs_root=docs_root)
    if not bool(arguments.get("rebuild_vector_index")):
        return {
            "status": "doc_index_refreshed_vector_rebuild_skipped",
            "doc_index": doc_index_summary,
            "next_command": (
                "call again with rebuild_vector_index=true or run tools\\design_kb.py refresh "
                "to rebuild .kb/design_kb.sqlite"
            ),
            "boundary": "DOC_INDEX refresh alone does not update vector search results",
        }
    indexer = (
        module.index_design_tree
        if bool(arguments.get("full_rebuild"))
        else module.incremental_index_design_tree
    )
    vector_summary = indexer(
        docs_root=docs_root,
        db_path=db_path,
        provider=str(arguments.get("provider") or DEFAULT_PROVIDER),
        model=str(arguments.get("model") or DEFAULT_MODEL),
        include_large_raw=bool(arguments.get("include_large_raw")),
        include_priorities=module.DEFAULT_INDEX_PRIORITIES,
        max_chunks=arguments.get("max_chunks"),
        progress=False,
    )
    return {
        "status": "ok",
        "doc_index": doc_index_summary,
        "vector_index": vector_summary,
        "boundary": "refresh updates developer retrieval only; query hits still require reading original files",
    }


def design_kb_query(arguments: JsonDict) -> JsonDict:
    module = load_design_kb_module()
    query_mode = str(arguments.get("query_mode") or "lexical")
    try:
        results = module.query_design_kb(
            db_path=Path(str(arguments.get("db") or DEFAULT_DESIGN_DB)),
            query=str(arguments["query"]),
            provider=str(arguments.get("provider") or DEFAULT_PROVIDER),
            model=str(arguments.get("model") or DEFAULT_MODEL),
            top_k=int(arguments.get("top_k") or 8),
            owner=optional_string(arguments.get("owner")),
            slice_id=optional_string(arguments.get("slice_id")),
            capability_id=optional_string(arguments.get("capability_id")),
            query_mode=query_mode,
        )
    except sqlite3.DatabaseError as exc:
        return {
            "status": "failed",
            "error_type": "sqlite_database_error",
            "error": str(exc),
            "db": str(arguments.get("db") or DEFAULT_DESIGN_DB),
            "results": [],
        }
    return {
        "status": "ok",
        "query_mode": query_mode,
        "results": [module.result_to_dict(result) for result in results],
        "boundary": "query hits are must-read pointers only, not capability promotion or scientific evidence",
    }


def design_kb_slice_gate(arguments: JsonDict) -> JsonDict:
    module = load_design_kb_module()
    slice_id = str(arguments["slice_id"])
    try:
        report = module.build_slice_gate_report(
            db_path=Path(str(arguments.get("db") or DEFAULT_DESIGN_DB)),
            slice_id=slice_id,
            provider=str(arguments.get("provider") or DEFAULT_PROVIDER),
            model=str(arguments.get("model") or DEFAULT_MODEL),
            top_k=int(arguments.get("top_k") or 5),
            query_mode=str(arguments.get("query_mode") or "lexical"),
        )
    except Exception as exc:
        # Keep the gate usable when the embedding provider or DB search path is slow/unavailable.
        report = {
            "status": "degraded",
            "slice_id": slice_id,
            "error": str(exc),
            "must_read": [
                str(DEFAULT_DESIGN_ROOT / "08_实施规格" / "04_SLICE_CARDS"),
                str(DEFAULT_DESIGN_ROOT / "08_实施规格" / "IMPLEMENTATION_QUEUE.yaml"),
            ],
        }
    report["boundary"] = (
        "read returned original files before editing; this is not implementation approval"
    )
    return report


def design_kb_read_doc(arguments: JsonDict) -> JsonDict:
    docs_root = Path(str(arguments.get("docs_root") or DEFAULT_DESIGN_ROOT))
    path = bounded_path(docs_root, str(arguments["path"]))
    start_line = int(arguments.get("start_line") or 1)
    max_lines = int(arguments.get("max_lines") or 160)
    max_chars = int(arguments.get("max_chars") or 20000)
    return read_text_window(
        path=path, start_line=start_line, max_lines=max_lines, max_chars=max_chars
    )


def legacy_reuse_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="legacy_search",
            description="Search old project files for behavior reuse candidates.",
            input_schema=object_schema(
                {
                    "query": {"type": "string"},
                    "roots": {"type": "array", "items": {"type": "string"}},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 100},
                    "max_file_bytes": {"type": "integer", "minimum": 1000, "maximum": 5000000},
                },
                required=["query"],
            ),
            handler=legacy_search,
        ),
        ToolSpec(
            name="legacy_read_file",
            description="Read a bounded window from an old project file.",
            input_schema=object_schema(
                {
                    "path": {"type": "string"},
                    "start_line": {"type": "integer", "minimum": 1},
                    "max_lines": {"type": "integer", "minimum": 1, "maximum": 500},
                    "max_chars": {"type": "integer", "minimum": 100, "maximum": 50000},
                },
                required=["path"],
            ),
            handler=legacy_read_file,
        ),
        ToolSpec(
            name="legacy_anchor_lookup",
            description="Look up stable legacy anchor IDs from the design tree anchor map.",
            input_schema=object_schema(
                {
                    "anchor_id": {"type": "string"},
                    "query": {"type": "string"},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 50},
                },
            ),
            handler=legacy_anchor_lookup,
        ),
        ToolSpec(
            name="legacy_list_roots",
            description="List configured old project roots and authority docs.",
            input_schema=object_schema({}),
            handler=lambda _arguments: legacy_list_roots(),
        ),
    ]


def legacy_roots(arguments: JsonDict | None = None) -> list[Path]:
    roots = []
    if arguments:
        for raw in arguments.get("roots") or []:
            roots.append(Path(str(raw)))
    if not roots:
        roots.append(DEFAULT_LEGACY_ROOT)
    return [root for root in roots if root.exists()]


def legacy_search(arguments: JsonDict) -> JsonDict:
    query = str(arguments["query"])
    pattern = query.lower()
    max_results = int(arguments.get("max_results") or 30)
    max_file_bytes = int(arguments.get("max_file_bytes") or 1_000_000)
    results: list[JsonDict] = []
    for root in legacy_roots(arguments):
        rg = local_command_path("rg")
        if rg != "rg" or shutil.which("rg"):
            rg_result = subprocess.run(
                [
                    rg,
                    "--fixed-strings",
                    "--ignore-case",
                    "--line-number",
                    "--no-heading",
                    "--max-filesize",
                    str(max_file_bytes),
                    query,
                    str(root),
                ],
                cwd=str(PROJECT_ROOT),
                text=True,
                capture_output=True,
                timeout=20,
                check=False,
            )
            for line in rg_result.stdout.splitlines():
                if len(results) >= max_results:
                    break
                try:
                    raw_path, raw_line, preview = line.split(":", 2)
                except ValueError:
                    continue
                results.append(
                    {
                        "path": raw_path,
                        "root": str(root),
                        "line": int(raw_line) if raw_line.isdigit() else raw_line,
                        "preview": compact_text(preview),
                    }
                )
            if len(results) >= max_results:
                break
            if rg_result.returncode in {0, 1}:
                continue
        for path in iter_text_files(root):
            if len(results) >= max_results:
                break
            try:
                if path.stat().st_size > max_file_bytes:
                    continue
                for line_number, line in enumerate(
                    path.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
                ):
                    if pattern in line.lower():
                        results.append(
                            {
                                "path": str(path),
                                "root": str(root),
                                "line": line_number,
                                "preview": compact_text(line),
                            }
                        )
                        break
            except OSError:
                continue
        if len(results) >= max_results:
            break
    return {
        "status": "ok",
        "query": query,
        "results": results,
        "boundary": "legacy hits are behavior references; do not import legacy packages as production dependencies",
    }


def legacy_read_file(arguments: JsonDict) -> JsonDict:
    allowed_roots = [*legacy_roots(), DEFAULT_DESIGN_ROOT]
    path = resolve_under_any_root(str(arguments["path"]), allowed_roots)
    return read_text_window(
        path=path,
        start_line=int(arguments.get("start_line") or 1),
        max_lines=int(arguments.get("max_lines") or 200),
        max_chars=int(arguments.get("max_chars") or 20000),
    )


def legacy_anchor_lookup(arguments: JsonDict) -> JsonDict:
    anchor_path = DEFAULT_DESIGN_ROOT / "08_实施规格" / "05_LEGACY_CODE_ANCHOR_MAP.yaml"
    if not anchor_path.exists():
        return {"status": "not_ready", "error": f"missing anchor map: {anchor_path}"}
    data = yaml.safe_load(anchor_path.read_text(encoding="utf-8")) or {}
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    anchor_id = optional_string(arguments.get("anchor_id"))
    query = optional_string(arguments.get("query"))
    max_results = int(arguments.get("max_results") or 20)
    matches: list[JsonDict] = []
    for item in flatten_yaml_items(data):
        rendered = yaml.safe_dump(item, allow_unicode=True, sort_keys=False)
        if anchor_id and anchor_id not in rendered:
            continue
        if query and query.lower() not in rendered.lower():
            continue
        matches.append(item)
        if len(matches) >= max_results:
            break
    if not anchor_id and not query:
        matches = [{"summary": "provide anchor_id or query", "map_bytes": len(text.encode())}]
    return {"status": "ok", "anchor_map": str(anchor_path), "results": matches}


def legacy_list_roots() -> JsonDict:
    return {
        "status": "ok",
        "roots": [
            {"path": str(DEFAULT_LEGACY_ROOT), "exists": DEFAULT_LEGACY_ROOT.exists()},
            {"path": str(DEFAULT_DESIGN_ROOT), "exists": DEFAULT_DESIGN_ROOT.exists()},
        ],
        "authority_hint": "Use legacy_search/read_file for old code and design_kb tools for target design.",
    }


def local_runtime_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="local_list_tools",
            description="List tools resolved on the current computer that can be called directly.",
            input_schema=object_schema({"filter": {"type": "string"}}),
            handler=local_list_tools,
        ),
        ToolSpec(
            name="local_get_tool",
            description="Return one local tool's resolved command path and call boundary.",
            input_schema=object_schema({"tool_id": {"type": "string"}}, required=["tool_id"]),
            handler=local_get_tool,
        ),
        ToolSpec(
            name="local_run_tool",
            description="Directly run a registered local tool or wrapper with structured stdout/stderr/artifact output.",
            input_schema=object_schema(
                {
                    "tool_id": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["tool_id"],
            ),
            handler=local_run_tool,
        ),
        ToolSpec(
            name="local_list_python_envs",
            description="List configured local Python environments.",
            input_schema=object_schema({}),
            handler=lambda _arguments: {"status": "ok", "python_envs": python_env_registry()},
        ),
        ToolSpec(
            name="local_run_python_env",
            description="Run code, a script, or a module in a registered local Python environment.",
            input_schema=object_schema(
                {
                    "env_id": {"type": "string"},
                    "code": {"type": "string"},
                    "script": {"type": "string"},
                    "module": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["env_id"],
            ),
            handler=local_run_python_env,
        ),
    ]


def wsl_runtime_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="wsl_list_commands",
            description="List audited WSL commands and WSL-backed local wrappers.",
            input_schema=object_schema({"filter": {"type": "string"}}),
            handler=wsl_list_commands,
        ),
        ToolSpec(
            name="wsl_run_command",
            description="Run a WSL executable directly with an argument array.",
            input_schema=object_schema(
                {
                    "executable": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["executable"],
            ),
            handler=wsl_run_command,
        ),
        ToolSpec(
            name="wsl_run_shell",
            description="Run a WSL bash command for module/source/pipeline/redirection workflows.",
            input_schema=object_schema(
                {
                    "command": {"type": "string"},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["command"],
            ),
            handler=wsl_run_shell,
        ),
        ToolSpec(
            name="wsl_run_python",
            description="Run code, a script, or a module through a WSL Python executable.",
            input_schema=object_schema(
                {
                    "python": {"type": "string"},
                    "code": {"type": "string"},
                    "script": {"type": "string"},
                    "module": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
            ),
            handler=wsl_run_python,
        ),
        ToolSpec(
            name="wsl_run_registered_tool",
            description="Run an audited WSL command or WSL-backed wrapper by tool ID.",
            input_schema=object_schema(
                {
                    "tool_id": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["tool_id"],
            ),
            handler=wsl_run_registered_tool,
        ),
    ]


def remote_cluster_tools() -> list[ToolSpec]:
    specs = [
        ToolSpec(
            name="remote_cluster_profile",
            description="Return the audited remote cluster profile, scheduler, modules, and science command hints.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                }
            ),
            handler=remote_cluster_profile,
        ),
        ToolSpec(
            name="remote_targets",
            description="Return discoverable remote SSH targets and aliases for remote MCP calls.",
            input_schema=object_schema({}),
            handler=remote_cluster_tool_handler("remote_targets"),
        ),
        ToolSpec(
            name="remote_run_command",
            description="Run a remote executable through SSH with a quoted argument array.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "executable": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["executable", "workdir"],
            ),
            handler=remote_run_command,
        ),
        ToolSpec(
            name="remote_run_shell",
            description="Run a remote shell command through SSH for module, queue, and log operations.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "command": {"type": "string"},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["command", "workdir"],
            ),
            handler=remote_run_shell,
        ),
        ToolSpec(
            name="remote_run_with_modules",
            description="Load remote environment modules and run a command in one SSH shell.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "modules": {"type": "array", "items": {"type": "string"}},
                    "executable": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["executable", "workdir"],
            ),
            handler=remote_run_with_modules,
        ),
        ToolSpec(
            name="remote_scheduler",
            description="Run audited scheduler observation or cancellation commands. Generic sbatch/qsub submission is blocked and must use an engine submission service.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "scheduler_command": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["scheduler_command"],
            ),
            handler=remote_scheduler,
        ),
        ToolSpec(
            name="remote_slurm_queue",
            description="Return a stable parsed Slurm queue view for project/user filtering.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "project_filter": {"type": "string"},
                    "engine": {"type": "string"},
                    "job_name_prefix": {"type": "string"},
                    "workdir_prefix": {"type": "string"},
                    "user": {"type": "string"},
                    "states": {"type": "array", "items": {"type": "string"}},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                    "scheduler_stdout": {"type": "string"},
                    "scheduler_match_count": {"type": "integer", "minimum": 0},
                },
            ),
            handler=remote_cluster_tool_handler("remote_slurm_queue"),
        ),
        ToolSpec(
            name="remote_node_status",
            description="Return a stable parsed Slurm node status view.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "nodes": {"type": "array", "items": {"type": "string"}},
                    "dedupe": {"type": "boolean"},
                    "full_node_only": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                    "fixture_partition_stdout": {"type": "string"},
                },
            ),
            handler=remote_cluster_tool_handler("remote_node_status"),
        ),
        ToolSpec(
            name="remote_job_detail",
            description="Return parsed scheduler job details for one or more Slurm job IDs.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "include_sacct": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                },
                required=["job_ids"],
            ),
            handler=remote_cluster_tool_handler("remote_job_detail"),
        ),
        ToolSpec(
            name="remote_project_tree",
            description="List a bounded local or remote project directory tree for task discovery.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "project_root": {"type": "string"},
                    "max_depth": {"type": "integer", "minimum": 0, "maximum": 8},
                    "max_entries": {"type": "integer", "minimum": 1, "maximum": 2000},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["project_root"],
            ),
            handler=remote_cluster_tool_handler("remote_project_tree"),
        ),
        ToolSpec(
            name="remote_vasp_progress",
            description="Summarize bounded OUTCAR/OSZICAR/vasp.err progress for local or remote VASP workdirs.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "workdirs": {"type": "array", "items": {"type": "string"}},
                    "lines": {"type": "integer", "minimum": 1, "maximum": 500},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                },
                required=["workdirs"],
            ),
            handler=remote_cluster_tool_handler("remote_vasp_progress"),
        ),
        ToolSpec(
            name="remote_vasp_monitor_snapshot",
            description=(
                "Return one coherent bounded Slurm/VASP monitor observation with a single "
                "client timestamp and transport receipt."
            ),
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "job_ids": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                        "maxItems": MONITOR_MAX_JOB_IDS,
                        "uniqueItems": True,
                    },
                    "workdirs": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                        "maxItems": MONITOR_MAX_WORKDIRS,
                        "uniqueItems": True,
                    },
                    "lines": {"type": "integer", "minimum": 1, "maximum": 500},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "queue_workdir_prefix": {"type": "string"},
                    "include_parser_files": {"type": "boolean", "default": False},
                    "include_structure_files": {"type": "boolean", "default": False},
                    "walltime_minimum_loops": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 100,
                        "default": 10,
                    },
                }
            ),
            handler=remote_cluster_tool_handler("remote_vasp_monitor_snapshot"),
            output_schema=MonitorSnapshotReceipt.model_json_schema(),
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": True,
            },
            examples=(
                {
                    "target": "yzw-cluster",
                    "job_ids": ["41544"],
                    "workdirs": ["/home/gengzi/yzw/vasp/projects/example/run"],
                    "lines": 80,
                },
            ),
        ),
        ToolSpec(
            name="remote_task_layout_profile",
            description="Return the shared remote task layout policy plus engine-specific file roles for VASP, Gaussian, MD, and ML.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "engine": {"type": "string"},
                    "remote_root": {"type": "string"},
                }
            ),
            handler=remote_task_layout_profile,
        ),
        ToolSpec(
            name="remote_task_path_plan",
            description="Plan canonical remote project/task/run directories from the shared yzw layout and an engine-specific profile.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "engine": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "project_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "stage_id": {"type": "string"},
                    "run_id": {"type": "string"},
                    "naming_policy": {"type": "string"},
                },
                required=["engine", "logical_task_id"],
            ),
            handler=remote_task_path_plan,
        ),
        ToolSpec(
            name="remote_task_path_audit",
            description="Audit whether a local or remote task directory follows the shared layout and engine-specific file-role policy.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "engine": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "workdir": {"type": "string"},
                    "project_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "stage_id": {"type": "string"},
                    "run_id": {"type": "string"},
                    "naming_policy": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                },
                required=["engine", "workdir"],
            ),
            handler=remote_task_path_audit,
        ),
        ToolSpec(
            name="remote_task_materialize_dirs",
            description="Create canonical remote/local task directories and a layout policy manifest after authorization.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "engine": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "project_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "stage_id": {"type": "string"},
                    "run_id": {"type": "string"},
                    "naming_policy": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "resources": {"type": "object"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["engine", "logical_task_id"],
            ),
            handler=remote_task_materialize_dirs,
        ),
        ToolSpec(
            name="remote_tail_file",
            description="Tail a remote text log or output file through SSH.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "path": {"type": "string"},
                    "lines": {"type": "integer", "minimum": 1, "maximum": 5000},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "missing_policy": {
                        "type": "string",
                        "enum": ["required", "report", "not_applicable"],
                        "default": "required",
                    },
                },
                required=["path"],
            ),
            handler=remote_tail_file,
        ),
        ToolSpec(
            name="remote_stage_vasp_input_bundle",
            description="Retired overwrite-capable VASP staging entrypoint. Always blocks and directs callers to the immutable VASP staging service.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "local_bundle_dir": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["local_bundle_dir", "remote_workdir"],
            ),
            handler=remote_stage_vasp_input_bundle,
        ),
        ToolSpec(
            name="remote_submit_short_smoke_job",
            description="Run one fixed bounded hostname or whoami probe locally or remotely without scheduler submission.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "command": {
                        "type": "string",
                        "enum": ["hostname", "whoami"],
                        "default": "hostname",
                    },
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["workdir"],
            ),
            handler=remote_submit_short_smoke_job,
        ),
        ToolSpec(
            name="remote_tail_scheduler_logs",
            description="Tail scheduler stdout/stderr logs from remote/local workdirs.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "log_path": {"type": "string"},
                    "lines": {"type": "integer", "minimum": 1, "maximum": 5000},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["log_path"],
            ),
            handler=remote_tail_scheduler_logs,
        ),
        ToolSpec(
            name="remote_submit_gaussian_slurm",
            description="Submit a Gaussian job through Slurm after authorization ticket validation.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "input_file": {"type": "string"},
                    "job_name": {"type": "string"},
                    "module": {"type": "string"},
                    "script_path": {"type": "string"},
                    "resources": gaussian_submit_resources_schema(),
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "render_only": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["workdir", "input_file"],
            ),
            handler=remote_submit_gaussian_slurm,
        ),
        ToolSpec(
            name="remote_submit_gaussian_pbs",
            description="Submit a Gaussian job through PBS after authorization ticket validation.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "input_file": {"type": "string"},
                    "job_name": {"type": "string"},
                    "module": {"type": "string"},
                    "script_path": {"type": "string"},
                    "resources": gaussian_submit_resources_schema(),
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["workdir", "input_file"],
            ),
            handler=remote_submit_gaussian_pbs,
        ),
        ToolSpec(
            name="remote_submit_canonical_gaussian_task",
            description="Preflight one canonical Gaussian task, select an authorized Slurm node, write provenance, and submit it.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "input_file": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "stage_id": {"type": "string"},
                    "run_id": {"type": "string"},
                    "task_family": {"type": "string"},
                    "naming_policy": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "authorized_nodes": {"type": "array", "items": {"type": "string"}},
                    "partition_candidates": {"type": "array", "items": {"type": "string"}},
                    "resources": gaussian_submit_resources_schema(),
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "script_name": {"type": "string"},
                    "provenance_name": {"type": "string"},
                    "scratch_root": {"type": "string"},
                    "queue_allowed": {"type": "boolean"},
                    "allow_pending": {"type": "boolean"},
                    "dry_run": {"type": "boolean"},
                    "render_only": {"type": "boolean"},
                    "supersedes_job_ids": {"type": "array", "items": {"type": "string"}},
                    "recovery_reason": {"type": "string"},
                    "recovery_proposal": {"type": "object"},
                    "recovery_parent_task_id": {"type": "string"},
                    "recovery_parent_run_id": {"type": "string"},
                    "recovery_parent_attempt_id": {"type": "string"},
                    "recovery_parent_state": {"type": "string"},
                    "recovery_dependency_states": {"type": "array", "items": {"type": "string"}},
                    "recovery_isolated_scope": {"type": "string"},
                    "recovery_authorization_ref": {"type": "string"},
                    "recovery_snapshot_id": {"type": "string"},
                    "recovery_snapshot_sha256": {
                        "type": "string",
                        "pattern": "^[0-9a-f]{64}$",
                    },
                    "recovery_snapshot_fresh": {"type": "boolean"},
                    "recovery_new_attempt_id": {"type": "string"},
                    "recovery_prior_attempt_ids": {"type": "array", "items": {"type": "string"}},
                    "recovery_attempts_used": {"type": "integer", "minimum": 0},
                    "recovery_corrections_used": {"type": "integer", "minimum": 0},
                    "fixture_recovery_input_sha256": {
                        "type": "string",
                        "pattern": "^[0-9a-f]{64}$",
                    },
                    "local_or_remote_ledger_path": {"type": "string"},
                    "ledger_backend": {
                        "type": "string",
                        "enum": ["local", "remote"],
                        "description": "Ledger location, independent of compute backend. Defaults to compute backend; legacy Windows paths remain local. Use local explicitly for a Mac/Linux client path.",
                    },
                    "verbose": {"type": "boolean"},
                    "include_script_preview": {"type": "boolean"},
                    "include_provenance": {"type": "boolean"},
                    "include_execution": {"type": "boolean"},
                    "fixture_sinfo_stdout": {"type": "string"},
                    "fixture_squeue_stdout": {"type": "string"},
                    "fixture_preflight_stdout": {"type": "string"},
                    "fixture_link0_text": {"type": "string"},
                    "fixture_module_probe_stdout": {"type": "string"},
                    "fixture_module_probe_stderr": {"type": "string"},
                    "fixture_module_probe_exit_code": {"type": "integer"},
                    "fixture_sbatch_stdout": {"type": "string"},
                    "fixture_scontrol_stdout": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["workdir"],
            ),
            handler=remote_submit_canonical_gaussian_task,
        ),
        ToolSpec(
            name="remote_gaussian_adapt_node_resume_package",
            description="Rewrite Gaussian node-resume submission packages for 48/52/64/104 node classes while preserving provenance.",
            input_schema=object_schema(
                {
                    "package_path": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "node_classes": {"type": "array", "items": {"type": "string"}},
                    "resources_by_class": {"type": "object"},
                    "manifest_glob": {"type": "string"},
                    "overwrite": {"type": "boolean"},
                },
                required=["package_path"],
            ),
            handler=remote_gaussian_adapt_node_resume_package,
        ),
        ToolSpec(
            name="remote_gaussian_status",
            description="Return scheduler status for Gaussian job IDs or job names.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "include_sacct": {"type": "boolean"},
                    "job_name": {"type": "string"},
                    "fixture_stdout": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=remote_gaussian_status,
        ),
        ToolSpec(
            name="remote_gaussian_tail_log",
            description="Tail a Gaussian log file locally or remotely.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "log_path": {"type": "string"},
                    "lines": {"type": "integer", "minimum": 1, "maximum": 5000},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["log_path"],
            ),
            handler=remote_gaussian_tail_log,
        ),
        ToolSpec(
            name="remote_cancel_own_gaussian_job",
            description="Cancel an owned Gaussian scheduler job after authorization ticket validation.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "scheduler": {"type": "string"},
                    "job_id": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "resources": {"type": "object"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["job_id"],
            ),
            handler=remote_cancel_own_gaussian_job,
        ),
        ToolSpec(
            name="remote_gaussian_cleanup_scratch",
            description="Clean authorized Gaussian scratch paths after authorization ticket validation.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "scratch_path": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["scratch_path"],
            ),
            handler=remote_gaussian_cleanup_scratch,
        ),
        ToolSpec(
            name="remote_gaussian_module_probe",
            description="Probe remote Gaussian module and utility availability without submitting a job.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "module": {"type": "string"},
                    "utilities": {"type": "array", "items": {"type": "string"}},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=remote_gaussian_module_probe,
        ),
        ToolSpec(
            name="remote_gaussian_scratch_check",
            description="Check remote Gaussian scratch directory availability and free-space summary.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "scratch_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=remote_gaussian_scratch_check,
        ),
        ToolSpec(
            name="remote_rehome_own_pending_gaussian_job",
            description="Dry-run plan for safely replacing an own pending Gaussian job on another node/partition.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "job_id": {"type": "string"},
                    "target_node": {"type": "string"},
                    "target_partition": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "fixture_job_detail_stdout": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["job_id", "target_node", "target_partition"],
            ),
            handler=remote_rehome_own_pending_gaussian_job,
        ),
        ToolSpec(
            name="remote_collect_vasp_artifacts",
            description=(
                "Compatibility entry exposed by chem-remote-cluster for VASP artifact "
                "collection; delegates to the shared remote-transfer collector."
            ),
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "local_dir": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "dry_run": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["remote_workdir", "local_dir"],
            ),
            handler=remote_collect_vasp_artifacts,
        ),
        *vasp_remote_cluster_proxy_tools(),
    ]
    return remote_cluster_backend_contract(specs)


def remote_transfer_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="remote_transfer_profile",
            description="Return available local transfer commands and the default remote target.",
            input_schema=object_schema({}),
            handler=lambda _arguments: remote_transfer_profile(),
        ),
        ToolSpec(
            name="remote_transfer_get",
            description="Fetch a remote file or directory to the local machine using scp, sftp, rsync, or rclone.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "remote_path": {"type": "string"},
                    "local_path": {"type": "string"},
                    "method": {"type": "string"},
                    "create_parents": {"type": "boolean"},
                    "allowed_local_root": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["remote_path", "local_path", "allowed_local_root"],
            ),
            handler=remote_transfer_get,
        ),
        ToolSpec(
            name="remote_transfer_put",
            description="Send a local file or directory to the remote machine using scp, sftp, rsync, or rclone.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "local_path": {"type": "string"},
                    "remote_path": {"type": "string"},
                    "method": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["local_path", "remote_path"],
            ),
            handler=remote_transfer_put,
        ),
        ToolSpec(
            name="remote_rsync",
            description="Run a direct rsync transfer with explicit source, destination, and options.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "source": {"type": "string"},
                    "destination": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["source", "destination"],
            ),
            handler=remote_rsync,
        ),
        ToolSpec(
            name="remote_sftp_batch",
            description="Run explicit SFTP batch lines against the remote target.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "batch_lines": {"type": "array", "items": {"type": "string"}},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["batch_lines"],
            ),
            handler=remote_sftp_batch,
        ),
        ToolSpec(
            name="remote_rclone",
            description="Run a direct rclone copy/sync/move/check/list operation with explicit paths and options.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "subcommand": {"type": "string"},
                    "source": {"type": "string"},
                    "destination": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["subcommand"],
            ),
            handler=remote_rclone,
        ),
        ToolSpec(
            name="remote_checksum",
            description="Compute a local or remote checksum for transfer verification.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "location": {"type": "string"},
                    "path": {"type": "string"},
                    "algorithm": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["location", "path"],
            ),
            handler=remote_checksum,
        ),
        ToolSpec(
            name="remote_pack",
            description="Create a tar archive on the remote machine for artifact collection.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "archive_path": {"type": "string"},
                    "paths": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["archive_path", "paths"],
            ),
            handler=remote_pack,
        ),
        ToolSpec(
            name="remote_collect_vasp_artifacts",
            description="Collect selected VASP artifacts from remote/local workdir to local directory.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "local_dir": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "dry_run": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["remote_workdir", "local_dir"],
            ),
            handler=remote_collect_vasp_artifacts,
        ),
        ToolSpec(
            name="transfer_collect_task_artifacts_with_hash",
            description="Collect task artifacts and write a SHA-256 manifest.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "source_dir": {"type": "string"},
                    "local_dir": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "manifest_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["source_dir", "local_dir"],
            ),
            handler=transfer_collect_task_artifacts_with_hash,
        ),
        ToolSpec(
            name="remote_stage_gaussian_bundle",
            description="Stage a Gaussian input bundle to a local or remote workdir and write a manifest.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "local_bundle_dir": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "recursive": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["local_bundle_dir", "remote_workdir"],
            ),
            handler=remote_stage_gaussian_bundle,
        ),
        ToolSpec(
            name="remote_collect_gaussian_outputs",
            description="Collect Gaussian log/checkpoint/fchk/cube outputs to a local directory.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "local_dir": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "recursive": {"type": "boolean"},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["remote_workdir", "local_dir"],
            ),
            handler=remote_collect_gaussian_outputs,
        ),
        ToolSpec(
            name="remote_gaussian_hash_check",
            description="Compute local or remote Gaussian artifact hashes for transfer verification.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "path": {"type": "string"},
                    "algorithm": {"type": "string"},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["path"],
            ),
            handler=remote_gaussian_hash_check,
        ),
    ]


def vaspkit_vtst_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="vaspkit_vtst_profile",
            description="Return audited VASPKIT/VTST availability and optionally probe the remote executable.",
            input_schema=object_schema(
                {
                    "probe_remote": {"type": "boolean"},
                    "target": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=vaspkit_vtst_profile,
        ),
        ToolSpec(
            name="vaspkit_run_task",
            description="Run VASPKIT interactively by feeding task/menu lines on WSL or the remote cluster.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "task_lines": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "target": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["backend", "task_lines"],
            ),
            handler=vaspkit_run_task,
        ),
        ToolSpec(
            name="vaspkit_run_command",
            description="Run a VASPKIT-family executable with optional stdin lines on WSL or remote.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "executable": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "stdin_lines": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "target": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["backend"],
            ),
            handler=vaspkit_run_command,
        ),
        ToolSpec(
            name="vtst_run_script",
            description="Run a VTST script such as nebmake.pl, nebresults.pl, or vfin.pl on WSL or remote.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "script_name": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "target": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["backend", "script_name"],
            ),
            handler=vtst_run_script,
        ),
        ToolSpec(
            name="vaspkit_generate_kpoints",
            description="Generate a KPOINTS file for Gamma, Monkhorst, slab-2d, or line-mode routes.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "mode": {"type": "string"},
                    "mesh": {"type": "array", "items": {"type": "integer"}},
                    "line_path": {"type": "array", "items": {"type": "string"}},
                    "write": {"type": "boolean"},
                },
                required=["workdir", "mode"],
            ),
            handler=vaspkit_generate_kpoints,
        ),
        ToolSpec(
            name="vaspkit_dos_postprocess",
            description="Parse or plan VASPKIT DOS post-processing from DOSCAR.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=vaspkit_dos_postprocess,
        ),
        ToolSpec(
            name="vaspkit_band_postprocess",
            description="Parse or plan VASPKIT band post-processing from EIGENVAL/PROCAR.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=vaspkit_band_postprocess,
        ),
        ToolSpec(
            name="vaspkit_neb_postprocess",
            description="Parse NEB energies and summarize VASPKIT/VTST post-processing readiness.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=vaspkit_neb_postprocess,
        ),
        ToolSpec(
            name="vtst_neb_check",
            description="Check VTST NEB directory/output readiness.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=vtst_neb_check,
        ),
        ToolSpec(
            name="vtst_neb_summarize",
            description="Summarize VTST NEB barrier, images, and force readiness.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=vtst_neb_summarize,
        ),
    ]


def local_list_tools(arguments: JsonDict) -> JsonDict:
    registry = local_tool_registry()
    filter_text = optional_string(arguments.get("filter"))
    tools = []
    for tool_id, entry in sorted(registry.items()):
        rendered = json.dumps(entry, ensure_ascii=False).lower()
        if (
            filter_text
            and filter_text.lower() not in rendered
            and filter_text.lower() not in tool_id
        ):
            continue
        tools.append({"tool_id": tool_id, **entry})
    return {"status": "ok", "tools": tools}


def local_get_tool(arguments: JsonDict) -> JsonDict:
    tool_id = str(arguments["tool_id"])
    registry = local_tool_registry()
    if tool_id not in registry:
        return {"status": "not_found", "tool_id": tool_id, "known_tool_count": len(registry)}
    return {"status": "ok", "tool_id": tool_id, **registry[tool_id]}


def local_run_tool(arguments: JsonDict) -> JsonDict:
    tool_id = str(arguments["tool_id"])
    registry = local_tool_registry()
    if tool_id not in registry:
        raise ValueError(f"unknown registered local tool: {tool_id}")
    entry = registry[tool_id]
    command = Path(str(entry["command"]))
    if not command.exists() and not str(entry["command"]):
        raise ValueError(f"tool has no resolved command path: {tool_id}")
    args = [str(arg) for arg in arguments.get("args") or []]
    return run_process(
        command=[str(command), *args],
        workdir=optional_string(arguments.get("workdir")),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id=tool_id,
        env_id=str(entry.get("env_id") or "local"),
        side_effect_level=str(entry.get("side_effect_level") or "P1_local_process"),
    )


def local_run_python_env(arguments: JsonDict) -> JsonDict:
    env_id = str(arguments["env_id"])
    registry = python_env_registry()
    if env_id not in registry:
        raise ValueError(f"unknown python env: {env_id}")
    python_path = Path(str(registry[env_id]["python"]))
    if not python_path.exists():
        raise ValueError(f"python env executable does not exist: {python_path}")
    code = optional_string(arguments.get("code"))
    script = optional_string(arguments.get("script"))
    module = optional_string(arguments.get("module"))
    selected = [value for value in [code, script, module] if value]
    if len(selected) != 1:
        raise ValueError("provide exactly one of code, script, or module")
    tail_args = [str(arg) for arg in arguments.get("args") or []]
    if code:
        command = [str(python_path), "-c", code, *tail_args]
    elif module:
        command = [str(python_path), "-m", module, *tail_args]
    else:
        command = [str(python_path), str(script), *tail_args]
    return run_process(
        command=command,
        workdir=optional_string(arguments.get("workdir")),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id="python",
        env_id=env_id,
        side_effect_level="P1_local_process",
    )


def wsl_list_commands(arguments: JsonDict) -> JsonDict:
    filter_text = optional_string(arguments.get("filter"))
    commands = []
    for tool_id, entry in sorted(wsl_command_registry().items()):
        rendered = json.dumps(entry, ensure_ascii=False).lower()
        if (
            filter_text
            and filter_text.lower() not in rendered
            and filter_text.lower() not in tool_id
        ):
            continue
        commands.append({"tool_id": tool_id, **entry})
    return {
        "status": "ok",
        "commands": commands,
        "boundary": "WSL audit entries and wrappers are developer runtime tools, not product capability promotion",
    }


def wsl_run_command(arguments: JsonDict) -> JsonDict:
    executable = str(arguments["executable"])
    args = [str(arg) for arg in arguments.get("args") or []]
    command = wsl_command_line(
        executable=executable,
        args=args,
        workdir=optional_string(arguments.get("workdir")),
    )
    return run_process(
        command=command,
        workdir=str(PROJECT_ROOT),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id=Path(executable).name,
        env_id="wsl",
        side_effect_level=classify_tool_side_effect(executable),
        qualification_boundary="WSL runtime result only; not final scientific success",
    )


def wsl_run_shell(arguments: JsonDict) -> JsonDict:
    shell_command = str(arguments["command"])
    workdir = optional_string(arguments.get("workdir"))
    if workdir:
        shell_command = f"cd {quote_linux(workdir)} && {shell_command}"
    return run_process(
        command=[wsl_executable(), "--exec", "bash", "-lc", shell_command],
        workdir=str(PROJECT_ROOT),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id="wsl-bash",
        env_id="wsl",
        side_effect_level="P2_local_wsl_shell",
        qualification_boundary="WSL shell result only; not final scientific success",
    )


def wsl_run_python(arguments: JsonDict) -> JsonDict:
    python_executable = str(arguments.get("python") or "python3")
    code = optional_string(arguments.get("code"))
    script = optional_string(arguments.get("script"))
    module = optional_string(arguments.get("module"))
    selected = [value for value in [code, script, module] if value]
    if len(selected) != 1:
        raise ValueError("provide exactly one of code, script, or module")
    tail_args = [str(arg) for arg in arguments.get("args") or []]
    if code:
        command_args = ["-c", code, *tail_args]
    elif module:
        command_args = ["-m", module, *tail_args]
    else:
        command_args = [str(script), *tail_args]
    return wsl_run_command(
        {
            "executable": python_executable,
            "args": command_args,
            "workdir": arguments.get("workdir"),
            "timeout_seconds": arguments.get("timeout_seconds") or 120,
            "expected_outputs": arguments.get("expected_outputs") or [],
        }
    )


def wsl_run_registered_tool(arguments: JsonDict) -> JsonDict:
    tool_id = str(arguments["tool_id"]).lower()
    args = [str(arg) for arg in arguments.get("args") or []]
    local_registry = local_tool_registry()
    if tool_id in local_registry and str(local_registry[tool_id].get("env_id")) == "wsl":
        return run_process(
            command=[str(local_registry[tool_id]["command"]), *args],
            workdir=optional_string(arguments.get("workdir")),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
            tool_id=tool_id,
            env_id="wsl-wrapper",
            side_effect_level=classify_tool_side_effect(tool_id),
            qualification_boundary="WSL-backed wrapper result only; not final scientific success",
        )
    wsl_registry = wsl_command_registry()
    if tool_id in wsl_registry and wsl_registry[tool_id].get("command"):
        return wsl_run_command(
            {
                "executable": str(wsl_registry[tool_id]["command"]),
                "args": args,
                "workdir": arguments.get("workdir"),
                "timeout_seconds": arguments.get("timeout_seconds") or 120,
                "expected_outputs": arguments.get("expected_outputs") or [],
            }
        )
    raise ValueError(f"unknown audited WSL tool: {tool_id}")


def remote_cluster_profile(arguments: JsonDict | None = None) -> JsonDict:
    arguments = arguments or {}
    requested_target = optional_string(arguments.get("target"))
    if requested_target == "default":
        effective_target = REMOTE_DEFAULT_TARGET
    else:
        effective_target = requested_target or REMOTE_DEFAULT_TARGET
    effective_root = optional_string(arguments.get("remote_root")) or REMOTE_PROJECT_ROOT
    if not effective_target or not effective_root:
        return {
            "status": "needs_configuration",
            "profile_id": REMOTE_PROFILE_ID,
            "default_target": effective_target or None,
            "remote_root": effective_root or None,
            "required_configuration": ["CHEM_REMOTE_SSH_TARGET", "CHEM_REMOTE_PROJECT_ROOT"],
            "can_promote_to_success": False,
        }
    target_aliases = dict(REMOTE_TARGET_ALIASES)
    target_aliases["default"] = effective_target
    target_aliases[REMOTE_PROFILE_ID] = effective_target
    targets = list(dict.fromkeys([REMOTE_PROFILE_ID, effective_target]))
    audit_text = read_audit_text("cluster-yzw-audit.txt", max_chars=30000)
    scheduler = [
        cmd
        for cmd in [
            "sbatch",
            "squeue",
            "sinfo",
            "sacct",
            "scontrol",
            "scancel",
            "qsub",
            "qstat",
            "qdel",
            "pbsnodes",
        ]
        if cmd in audit_text
    ]
    modules = [
        module
        for module in [
            "VASP/6.2.1",
            "VASP/5.4.4-jcpack",
            "VASPKIT/1.4.0",
            "vtstscripts/1029",
            "Gaussian/16.A03",
            "GROMACS/2022",
            "LAMMPS/2Jul2021",
            "CP2K/8.2-toolchain",
        ]
        if module in audit_text
    ]
    science_commands = [
        command
        for command in [
            "vasp_std",
            "vasp_gam",
            "vasp_ncl",
            "vaspkit",
            "g16",
            "gmx_mpi",
            "lmp_mpi",
            "cp2k.psmp",
            "bader",
            "ifermi",
            "btp2",
        ]
        if command in audit_text
    ]
    runner_transport_profile = SshSlurmTransportProfile(
        profile_id=f"{REMOTE_PROFILE_ID}.slurm",
        ssh_target=effective_target,
        remote_root=effective_root,
        ssh_executable=local_command_path("ssh"),
        allowed_commands=(
            "sbatch",
            "squeue",
            "sacct",
            "tail",
            "sha256sum",
            "scancel",
        ),
        connect_timeout_seconds=15,
        command_timeout_seconds=120,
        source_profile_ref=f"mcp.remote_cluster_profile:{REMOTE_PROFILE_ID}",
    )
    return {
        "status": "ok",
        "profile_id": REMOTE_PROFILE_ID,
        "default_target": effective_target,
        "remote_root": effective_root,
        "targets": targets,
        "target_aliases": target_aliases,
        "audit_path": str(DEFAULT_AUDIT_ROOT / "cluster-yzw-audit.txt"),
        "scheduler_commands": scheduler,
        "module_hints": modules,
        "science_commands": science_commands,
        "runner_transport_profile": runner_transport_profile.model_dump(mode="json"),
        "legacy_refs": [
            r"vasp_calculDFT\automation\services\remote_vaspkit_smoke_service.py",
            r"vasp_calculDFT\automation\services\remote_backend_capability_probe_service.py",
            r"cas_md_automation\src\cas_md_automation\remote\slurm.py",
        ],
        "boundary": "remote profile is an audited developer/runtime profile, not product authorization or scientific success",
    }


def remote_run_command(arguments: JsonDict) -> JsonDict:
    executable = str(arguments["executable"])
    args = [str(arg) for arg in arguments.get("args") or []]
    workdir = str(arguments["workdir"])
    policy_block = remote_generic_probe_admission_block(workdir=workdir, argv=[executable, *args])
    if policy_block:
        return policy_block
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    target = normalize_remote_target(optional_string(arguments.get("target")))
    side_effect_level = "P3_remote_probe"
    candidate = (
        f"remote_run_command executable={executable} "
        f"args={json.dumps(args, separators=(',', ':'))} "
        f"workdir={workdir} side_effect={side_effect_level}"
    )
    block = exact_remote_command_authorization_block(
        arguments,
        command_candidate=candidate,
        target=target,
        remote_paths=[workdir],
        timeout_seconds=timeout_seconds,
        side_effect_level=side_effect_level,
    )
    if block:
        return block
    remote_command = build_guarded_remote_probe_command(workdir=workdir, argv=[executable, *args])
    return run_remote_process(
        target=target,
        remote_command=remote_command,
        timeout_seconds=timeout_seconds,
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id=Path(executable).name,
        side_effect_level=side_effect_level,
    )


ENGINE_SPECIFIC_SCHEDULER_SUBMIT_COMMANDS = {"sbatch", "qsub"}
SHORT_SMOKE_PROBE_ARGV = {
    "hostname": ("hostname",),
    "whoami": ("whoami",),
}


def engine_specific_submit_required(*, entrypoint: str, requested_command: str) -> JsonDict:
    payload: JsonDict = {
        "status": "BLOCK",
        "failure_class": "engine_specific_submit_required",
        "blockers": ["engine_specific_submit_required"],
        "entrypoint": entrypoint,
        "requested_command": requested_command,
        "submission_performed": False,
        "resubmission_permitted": True,
        "can_promote_to_success": False,
        "side_effect_level": "P0_readonly",
    }
    normalized_command = requested_command.strip().lower()
    if normalized_command in ENGINE_SPECIFIC_SCHEDULER_SUBMIT_COMMANDS:
        payload["scheduler_command"] = normalized_command
    return payload


def shell_requests_scheduler_submit(command: str) -> bool:
    scheduler_literal = re.search(
        r"(^|[;&|()\s'\"`])(?:[^\s;&|()'\"`]+/)?(?:sbatch|qsub)(?=$|[;&|()\s'\"`])",
        command,
        flags=re.IGNORECASE,
    )
    dynamic_dispatch = re.search(
        r"(?:\$|`|(^|[;&|()\s])(?:[A-Za-z_][A-Za-z0-9_]*\s*=|eval\b|source\b|alias\b|function\b|(?:ba|da|k|z)?sh\b|csh\b|tcsh\b|\.\.?/[^\s;&|()]+\.(?:sh|bash|pbs|sbatch)\b))",
        command,
        flags=re.IGNORECASE,
    )
    return scheduler_literal is not None or dynamic_dispatch is not None


def generic_scheduler_submit_block(command_text: str, *, entrypoint: str) -> JsonDict | None:
    if not shell_requests_scheduler_submit(command_text):
        return None
    match = re.search(
        r"(^|[;&|()\s'\"`])(?:[^\s;&|()'\"`]+/)?(?P<command>sbatch|qsub)(?=$|[;&|()\s'\"`])",
        command_text,
        flags=re.IGNORECASE,
    )
    payload = engine_specific_submit_required(
        entrypoint=entrypoint,
        requested_command=command_text,
    )
    payload.update(
        {
            "scheduler_command": match.group("command").lower() if match else "dynamic",
            "remote_scheduler_mutation_executed": False,
            "command_preview": command_text,
        }
    )
    return payload


def remote_run_shell(arguments: JsonDict) -> JsonDict:
    command = str(arguments["command"])
    if shell_requests_scheduler_submit(command):
        return engine_specific_submit_required(
            entrypoint="remote_run_shell",
            requested_command=command,
        )
    workdir = optional_string(arguments.get("workdir"))
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    expected_outputs = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    target = normalize_remote_target(optional_string(arguments.get("target")))
    side_effect_level = classify_remote_shell_side_effect(command)
    if not workdir:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker="remote_workdir_required",
        )
    candidate = canonical_remote_mutation_command(
        "remote_run_shell",
        command=command,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_outputs,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_run_shell",
        command_candidate=candidate,
        target=target,
        remote_paths=[workdir],
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_outputs,
        side_effect_level=side_effect_level,
    )
    if block:
        return block
    return run_remote_process(
        target=target,
        remote_command=command,
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_outputs,
        tool_id="remote-shell",
        side_effect_level=side_effect_level,
    )


def classify_remote_shell_side_effect(command: str) -> str:
    lowered = command.lower()
    if re.search(r"(^|[;&|()\s])(?:sbatch|scancel|qsub|qdel)\b", lowered):
        return "P5_remote_scheduler_write"
    if re.search(r"(^|[;&|()\s])scontrol\s+update\b", lowered):
        return "P5_remote_scheduler_write"
    if re.search(r"(^|[;&|()\s])(?:rm|mv|cp|rsync|scp|mkdir|touch|cat\s*>)\b", lowered):
        return "P4_remote_file_write"
    return "P3_remote_shell"


def remote_run_with_modules(arguments: JsonDict) -> JsonDict:
    modules = [str(module) for module in arguments.get("modules") or []]
    executable = str(arguments["executable"])
    args = [str(arg) for arg in arguments.get("args") or []]
    if shell_requests_scheduler_submit(" ".join([executable, *args])):
        return engine_specific_submit_required(
            entrypoint="remote_run_with_modules",
            requested_command=executable,
        )
    workdir = str(arguments["workdir"])
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    expected_outputs = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    target = normalize_remote_target(optional_string(arguments.get("target")))
    side_effect_level = classify_tool_side_effect(executable)
    candidate = canonical_remote_mutation_command(
        "remote_run_with_modules",
        modules=modules,
        executable=executable,
        args=args,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_outputs,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_run_with_modules",
        command_candidate=candidate,
        target=target,
        remote_paths=[workdir],
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_outputs,
        side_effect_level=side_effect_level,
    )
    if block:
        return block
    lines = ["set -e"]
    lines.append(f"cd {quote_linux(workdir)}")
    for module in modules:
        lines.append(f"module load {quote_linux(module)}")
    lines.append(quote_linux_args([executable, *args]))
    remote_command = "bash -lc " + quote_linux("\n".join(lines))
    return run_remote_process(
        target=target,
        remote_command=remote_command,
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_outputs,
        tool_id=Path(executable).name,
        side_effect_level=side_effect_level,
    )


def remote_stage_vasp_input_bundle(arguments: JsonDict) -> JsonDict:
    return {
        "status": "BLOCK",
        "failure_class": "submission_entrypoint_policy",
        "blockers": ["immutable_vasp_staging_service_required"],
        "backend": str(arguments.get("backend") or "remote").lower(),
        "local_bundle_dir": optional_string(arguments.get("local_bundle_dir")),
        "remote_workdir": optional_string(arguments.get("remote_workdir")),
        "submission_performed": False,
        "resubmission_permitted": True,
        "can_promote_to_success": False,
        "side_effect_level": "P0_readonly",
    }


def remote_submit_short_smoke_job(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    workdir = str(arguments["workdir"])
    command = str(arguments.get("command") or "hostname")
    probe_argv = SHORT_SMOKE_PROBE_ARGV.get(command)
    if probe_argv is None:
        return remote_generic_probe_policy_denial("short_smoke_probe_not_allowed")
    if backend == "local":
        return run_process(
            command=list(probe_argv),
            workdir=workdir,
            timeout_seconds=int(arguments.get("timeout_seconds") or 60),
            expected_outputs=[],
            tool_id="local-short-smoke",
            env_id="local",
            side_effect_level="P2_local_process",
            qualification_boundary="short smoke command result only",
        )
    timeout_seconds = int(arguments.get("timeout_seconds") or 60)
    target = normalize_remote_target(optional_string(arguments.get("target")))
    policy_block = remote_generic_probe_admission_block(
        workdir=workdir,
        argv=list(probe_argv),
    )
    if policy_block:
        return policy_block
    side_effect_level = "P3_remote_probe"
    candidate = (
        "remote_submit_short_smoke_job backend=remote "
        f"command={json.dumps(command, separators=(',', ':'))} "
        f"workdir={workdir} side_effect={side_effect_level}"
    )
    block = exact_remote_command_authorization_block(
        arguments,
        command_candidate=candidate,
        target=target,
        remote_paths=[workdir],
        timeout_seconds=timeout_seconds,
        side_effect_level=side_effect_level,
    )
    if block:
        return block
    return run_remote_process(
        target=target,
        remote_command=build_guarded_remote_probe_command(
            workdir=workdir,
            argv=list(probe_argv),
        ),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="remote-short-smoke",
        side_effect_level="P3_remote_probe",
    )


def canonical_remote_mutation_command(action: str, **bindings: object) -> str:
    encoded = [
        f"{name}={json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'))}"
        for name, value in bindings.items()
    ]
    return " ".join([action, *encoded])


def admit_remote_mutation(
    arguments: JsonDict,
    *,
    action: str,
    command_candidate: str,
    target: str,
    remote_paths: list[str],
    timeout_seconds: int,
    side_effect_level: str,
    expected_artifacts: list[str] | None = None,
) -> tuple[JsonDict | None, JsonDict]:
    namespace_paths = [str(path).strip() for path in remote_paths if str(path).strip()]
    namespace_blockers: list[str] = []
    if not namespace_paths:
        namespace_blockers.append("authorization_remote_namespace_required")
    is_remote = str(arguments.get("backend") or "remote").strip().lower() != "local"
    if is_remote:
        if not REMOTE_PROJECT_ROOT.strip():
            namespace_blockers.append("remote_root_not_configured")
        for path in namespace_paths:
            blocker = remote_read_path_blocker(path)
            if blocker:
                namespace_blockers.append(blocker)
    if namespace_blockers:
        blocked = {
            "status": "BLOCK",
            "failure_class": "remote_namespace_required",
            "blockers": sorted(set(namespace_blockers)),
            "action": action,
            "remote_paths": namespace_paths,
            "side_effect_level": side_effect_level,
            "side_effects_executed": False,
            "can_promote_to_success": False,
        }
        return blocked, {"status": "denied", "blockers": blocked["blockers"]}
    token = optional_string(arguments.get("authorization_ticket"))
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if token:
        authorization: JsonDict = {
            "status": "missing",
            "mode": "inline_rejected",
            "blockers": ["authorization_ticket_path_required"],
        }
    elif not ticket_path:
        authorization = {
            "status": "missing",
            "mode": "file",
            "blockers": ["authorization_ticket_required"],
        }
    else:
        raw_resources = arguments.get("resources")
        resources = dict(raw_resources) if isinstance(raw_resources, dict) else {}
        resources["walltime"] = seconds_to_walltime(timeout_seconds)
        authorization = validate_authorization_ticket_scope(
            ticket_path=ticket_path,
            command_candidates=[command_candidate],
            target=target,
            remote_paths=remote_paths,
            resources=resources,
            expected_artifacts=expected_artifacts or [],
            require_exact_command=True,
            require_remote_namespace=True,
        )
    if authorization.get("status") == "authorized":
        return None, authorization
    return {
        "status": "BLOCK",
        "failure_class": "authorization_required",
        "blockers": list(authorization.get("blockers") or ["authorization_ticket_required"]),
        "authorization": authorization,
        "action": action,
        "command_candidate": command_candidate,
        "side_effect_level": side_effect_level,
        "can_promote_to_success": False,
    }, authorization


def exact_remote_command_authorization_block(
    arguments: JsonDict,
    *,
    command_candidate: str,
    target: str,
    remote_paths: list[str],
    timeout_seconds: int,
    side_effect_level: str,
) -> JsonDict | None:
    block, _authorization = admit_remote_mutation(
        arguments,
        action=command_candidate.split(" ", 1)[0],
        command_candidate=command_candidate,
        target=target,
        remote_paths=remote_paths,
        timeout_seconds=timeout_seconds,
        side_effect_level=side_effect_level,
    )
    return block


REMOTE_GENERIC_NO_ARGUMENT_PROBES = {
    "free",
    "hostname",
    "id",
    "pwd",
    "sacct",
    "sinfo",
    "squeue",
    "true",
    "uname",
    "uptime",
    "whoami",
}


def remote_generic_probe_admission_block(*, workdir: str, argv: list[str]) -> JsonDict | None:
    path_blocker = remote_read_path_blocker(workdir)
    if path_blocker:
        return remote_generic_probe_policy_denial(path_blocker)
    if remote_generic_probe_argv_allowed(argv):
        return None
    return remote_generic_probe_policy_denial()


def remote_generic_probe_argv(command: str) -> list[str] | None:
    if re.search(r"[;&|()<>`$\r\n]", command):
        return None
    try:
        argv = shlex.split(command, posix=True)
    except ValueError:
        return None
    return argv or None


def remote_generic_probe_argv_allowed(argv: list[str]) -> bool:
    if not argv:
        return False
    executable = argv[0]
    if any(separator in executable for separator in ("/", "\\", ".")):
        return False
    args = argv[1:]
    if executable in {"echo", "printf"}:
        return True
    if executable == "date":
        format_count = sum(1 for arg in args if arg.startswith("+") and len(arg) > 1)
        return (
            bool(args)
            and format_count <= 1
            and all(
                arg in {"-u", "--utc", "--universal"} or (arg.startswith("+") and len(arg) > 1)
                for arg in args
            )
        )
    return executable in REMOTE_GENERIC_NO_ARGUMENT_PROBES and not args


def build_guarded_remote_probe_command(
    *, workdir: str, argv: list[str], remote_root: str = REMOTE_PROJECT_ROOT
) -> str:
    script = "\n".join(
        [
            "set -eu",
            "PATH=/usr/bin:/bin:/usr/sbin:/sbin",
            "export PATH",
            "probe_block() {",
            '  printf "__CHEM_REMOTE_PROBE_BLOCK__|%s\\n" "$1" >&2',
            '  exit "$2"',
            "}",
            'resolved_root=$(readlink -f -- "$1") || probe_block root_unresolved 64',
            '[ -d "$resolved_root" ] || probe_block root_not_directory 65',
            'resolved_workdir=$(readlink -f -- "$2") || probe_block workdir_unresolved 66',
            '[ -d "$resolved_workdir" ] || probe_block workdir_not_directory 67',
            'case "$resolved_workdir" in',
            '  "$resolved_root"|"$resolved_root"/*) ;;',
            "  *) probe_block workdir_outside_configured_root 68 ;;",
            "esac",
            'requested_executable="$3"',
            'executable_candidate=$(command -v "$requested_executable" 2>/dev/null || true)',
            'case "$executable_candidate" in',
            "  /*) ;;",
            "  *)",
            "    executable_candidate=",
            "    for trusted_dir in /usr/bin /bin /usr/sbin /sbin; do",
            '      if [ -f "$trusted_dir/$requested_executable" ] && [ -x "$trusted_dir/$requested_executable" ]; then',
            '        executable_candidate="$trusted_dir/$requested_executable"',
            "        break",
            "      fi",
            "    done",
            "    ;;",
            "esac",
            '[ -n "$executable_candidate" ] || probe_block executable_unresolved 69',
            'resolved_executable=$(readlink -f -- "$executable_candidate") || probe_block executable_unresolved 69',
            'case "$resolved_executable" in',
            "  /usr/bin/*|/bin/*|/usr/sbin/*|/sbin/*) ;;",
            "  *) probe_block executable_outside_trusted_system_path 70 ;;",
            "esac",
            'case "$resolved_executable" in',
            '  */"$requested_executable") ;;',
            "  *) probe_block executable_basename_mismatch 71 ;;",
            "esac",
            "shift 3",
            'case "$requested_executable" in',
            "  echo|printf) ;;",
            "  date)",
            '    [ "$#" -gt 0 ] || probe_block argument_policy_mismatch 72',
            "    date_format_count=0",
            '    for argument in "$@"; do',
            '      case "$argument" in',
            "        -u|--utc|--universal) ;;",
            "        +?*)",
            "          date_format_count=$((date_format_count + 1))",
            '          [ "$date_format_count" -le 1 ] || probe_block argument_policy_mismatch 72',
            "          ;;",
            "        *) probe_block argument_policy_mismatch 72 ;;",
            "      esac",
            "    done",
            "    ;;",
            "  free|hostname|id|pwd|sacct|sinfo|squeue|true|uname|uptime|whoami)",
            '    [ "$#" -eq 0 ] || probe_block argument_policy_mismatch 72',
            "    ;;",
            "  *) probe_block executable_policy_mismatch 72 ;;",
            "esac",
            'cd -- "$resolved_workdir" || probe_block workdir_cd_failed 73',
            'exec "$resolved_executable" "$@" || probe_block executable_exec_failed 74',
        ]
    )
    return (
        "/bin/bash -lc "
        + quote_linux(script)
        + " -- "
        + quote_linux_args([remote_root, workdir, *argv])
    )


def remote_generic_probe_policy_denial(
    blocker: str = "dedicated_remote_tool_required",
) -> JsonDict:
    return {
        "status": "BLOCK",
        "failure_class": "remote_command_policy",
        "blockers": [blocker],
        "can_promote_to_success": False,
    }


def seconds_to_walltime(seconds: int) -> str:
    hours, remainder = divmod(max(0, seconds), 3600)
    minutes, seconds_part = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds_part:02d}"


def remote_task_layout_profile(arguments: JsonDict) -> JsonDict:
    engine = normalize_task_layout_engine(optional_string(arguments.get("engine")) or "all")
    remote_root = optional_string(arguments.get("remote_root")) or REMOTE_PROJECT_ROOT
    profiles = remote_task_engine_profiles()
    selected = profiles if engine == "all" else {engine: profiles[engine]}
    return {
        "status": "ok",
        "target": normalize_remote_target(optional_string(arguments.get("target"))),
        "remote_root": remote_root,
        "shared_layout": shared_remote_task_layout(remote_root),
        "engine_profiles": selected,
        "boundary": "layout policy only; does not create directories or validate scientific readiness",
        "can_promote_to_success": False,
    }


def remote_task_path_plan(arguments: JsonDict) -> JsonDict:
    engine = normalize_task_layout_engine(str(arguments["engine"]))
    remote_root = optional_string(arguments.get("remote_root")) or REMOTE_PROJECT_ROOT
    project_id = optional_string(arguments.get("project_id")) or "default_project"
    campaign_id = optional_string(arguments.get("campaign_id")) or "default_campaign"
    logical_task_id = str(arguments["logical_task_id"])
    stage_id = optional_string(arguments.get("stage_id")) or normalize_layout_slug(logical_task_id)
    run_id = optional_string(arguments.get("run_id")) or "run_current"
    naming_policy = optional_string(arguments.get("naming_policy")) or "snake_case"
    plan = build_remote_task_layout_plan(
        engine=engine,
        remote_root=remote_root,
        project_id=project_id,
        campaign_id=campaign_id,
        logical_task_id=logical_task_id,
        stage_id=stage_id,
        run_id=run_id,
        naming_policy=naming_policy,
    )
    return {"status": "ok", **plan}


def remote_task_path_audit(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    plan_payload = remote_task_path_plan(arguments)
    plan = plan_payload["plan"]
    workdir = str(arguments["workdir"]).rstrip("/")
    expected = str(plan["workdir"]).rstrip("/")
    findings = []
    if workdir != expected:
        findings.append(
            {
                "code": "layout.workdir_mismatch",
                "severity": "WARN",
                "expected": expected,
                "actual": workdir,
            }
        )
    if backend == "local":
        inventory = local_layout_inventory(Path(workdir), plan["required_directories"])
        execution = {"status": "local"}
    else:
        inventory, execution = remote_layout_inventory(
            arguments, workdir, plan["required_directories"]
        )
    for item in inventory:
        if item["role"] in plan["required_directories"] and not item["exists"]:
            findings.append(
                {
                    "code": "layout.required_directory_missing",
                    "severity": "BLOCK",
                    "role": item["role"],
                    "path": item["path"],
                }
            )
    status = "PASS" if not any(item["severity"] == "BLOCK" for item in findings) else "BLOCK"
    return {
        "status": status,
        "backend": backend,
        "target": normalize_remote_target(optional_string(arguments.get("target"))),
        "engine": plan["engine"],
        "workdir": workdir,
        "expected_workdir": expected,
        "plan": plan,
        "inventory": inventory,
        "findings": findings,
        "execution": execution,
        "boundary": "layout and file-role audit only; engine-specific scientific checks stay in engine MCPs",
        "can_promote_to_success": False,
    }


def remote_task_materialize_dirs(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    if backend not in {"local", "remote"}:
        return {
            "status": "BLOCK",
            "failure_class": "backend_invalid",
            "blockers": ["backend_must_be_local_or_remote"],
            "side_effects_executed": False,
            "can_promote_to_success": False,
        }
    if backend == "remote" and not optional_string(arguments.get("remote_root")):
        return {
            "status": "BLOCK",
            "failure_class": "remote_namespace_required",
            "blockers": ["remote_root_required_for_remote_materialization"],
            "side_effects_executed": False,
            "can_promote_to_success": False,
        }
    layout = remote_task_path_plan(arguments)
    plan = layout["plan"]
    directories = [str(path) for path in plan["directories"].values()]
    remote_root = str(arguments.get("remote_root") or REMOTE_PROJECT_ROOT)
    manifest_path = f"{str(plan['directories']['provenance']).rstrip('/')}/layout_policy.json"
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    resources = dict(arguments.get("resources") or {})
    target = normalize_remote_target(optional_string(arguments.get("target")))
    expected_artifacts = ["layout_policy.json"]
    candidate = canonical_remote_mutation_command(
        "remote_task_materialize_dirs",
        backend=backend,
        target=target,
        engine=str(arguments["engine"]),
        directories=directories,
        manifest_path=manifest_path,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, authorization = admit_remote_mutation(
        arguments,
        action="remote_task_materialize_dirs",
        command_candidate=candidate,
        target=target,
        remote_paths=[*directories, manifest_path],
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P3_remote_file_write",
    )
    if block:
        return block
    manifest = build_remote_task_layout_manifest(layout, authorization)
    if backend == "local":
        for path in plan["directories"].values():
            Path(str(path)).mkdir(parents=True, exist_ok=True)
        manifest_path = Path(str(plan["directories"]["provenance"])) / "layout_policy.json"
        write_text_lf(manifest_path, json.dumps(manifest, indent=2))
        execution = {"status": "completed", "mode": "local"}
    else:
        script = "\n".join(
            [
                "set -euo pipefail",
                'materialize_block() { printf \'remote_materialize_block|%s\\n\' "$1" >&2; exit "$2"; }',
                'resolved_configured_root=$(readlink -f -- "$1") || materialize_block configured_root_unresolved 64',
                'resolved_workdir=$(readlink -f -- "$2") || materialize_block workdir_unresolved 65',
                'expected_workdir="$3"',
                '[ "$resolved_workdir" = "$expected_workdir" ] || materialize_block workdir_canonical_mismatch 66',
                'case "$resolved_workdir" in',
                '  "$resolved_configured_root"|"$resolved_configured_root"/*) ;;',
                "  *) materialize_block workdir_outside_configured_root 67 ;;",
                "esac",
                'cd -- "$resolved_workdir"',
                '[ "$(pwd -P)" = "$expected_workdir" ] || materialize_block workdir_changed 68',
                "shift 3",
                'manifest_path="$1"',
                "shift",
                'for requested_dir in "$@"; do',
                '  canonical_dir=$(readlink -m -- "$requested_dir") || materialize_block directory_unresolved 69',
                '  case "$canonical_dir" in',
                '    "$resolved_workdir"|"$resolved_workdir"/*) ;;',
                "    *) materialize_block directory_outside_workdir 70 ;;",
                "  esac",
                '  mkdir -p -- "$canonical_dir"',
                '  [ "$(readlink -f -- "$canonical_dir")" = "$canonical_dir" ] || materialize_block directory_canonical_mismatch 71',
                "done",
                'manifest_parent=$(readlink -f -- "$(dirname -- "$manifest_path")") || materialize_block manifest_parent_unresolved 72',
                'case "$manifest_parent" in',
                '  "$resolved_workdir"|"$resolved_workdir"/*) ;;',
                "  *) materialize_block manifest_outside_workdir 73 ;;",
                "esac",
                'cat > "$manifest_path"',
            ]
        )
        command = (
            "bash -lc "
            + quote_linux(script)
            + " -- "
            + quote_linux_args(
                [
                    REMOTE_PROJECT_ROOT,
                    remote_root,
                    normalize_remote_path_text(remote_root),
                    manifest_path,
                    *directories,
                ]
            )
        )
        execution = run_remote_process(
            target=target,
            remote_command=command,
            timeout_seconds=timeout_seconds,
            expected_outputs=[],
            tool_id="remote-task-layout-materialize",
            side_effect_level="P3_remote_file_write",
            stdin_text=json.dumps(manifest, indent=2),
        )
    return {
        "status": "ok" if execution.get("status") == "completed" else "BLOCK",
        "backend": backend,
        "target": normalize_remote_target(optional_string(arguments.get("target"))),
        "plan": layout,
        "manifest": manifest,
        "manifest_path": str(manifest_path),
        "execution": execution,
        "authorization": authorization,
        "side_effect_level": "P3_remote_file_write",
        "can_promote_to_success": False,
    }


def shared_remote_task_layout(remote_root: str) -> JsonDict:
    return {
        "remote_root": remote_root,
        "observed_top_level": {
            "admin": f"{remote_root.rstrip('/')}/00_admin",
            "shared": f"{remote_root.rstrip('/')}/01_shared",
            "vasp": f"{remote_root.rstrip('/')}/vasp",
            "gaussian": f"{remote_root.rstrip('/')}/gaussian",
            "md": f"{remote_root.rstrip('/')}/md",
            "ml": f"{remote_root.rstrip('/')}/ml",
        },
        "identity_layers": [
            "engine_root",
            "projects",
            "project_id",
            "campaign_id",
            "logical_task_id",
            "stage_id",
            "run_id",
        ],
        "required_run_directories": [
            "input",
            "submit",
            "logs",
            "output",
            "provenance",
            "scratch",
            "artifacts",
        ],
    }


def remote_task_engine_profiles() -> dict[str, JsonDict]:
    return {
        "vasp": {
            "engine_root": "vasp",
            "input_roles": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
            "output_roles": ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml", "vasp.err"],
            "submit_roles": ["*.sbatch", "*.pbs", "*.vasp", "*.sh"],
            "preferred_submit_tool": "submit_canonical_vasp_task",
            "notes": "POTCAR is licensed material; provenance must record source and order.",
        },
        "gaussian": {
            "engine_root": "gaussian",
            "input_roles": ["*.gjf", "*.com", "*.chk", "*.fchk"],
            "output_roles": ["*.log", "*.out", "*.chk", "*.fchk", "*.cube"],
            "submit_roles": ["*.sbatch", "*.pbs", "*.sh"],
            "preferred_submit_tool": "remote_submit_canonical_gaussian_task",
            "notes": "Execution must go through scheduler compute nodes; login-node g16 execution is not an acceptance path.",
        },
        "md": {
            "engine_root": "md",
            "input_roles": ["topology", "coordinates", "mdp/in/control", "forcefield"],
            "output_roles": ["trajectory", "energy", "log", "checkpoint", "final_structure"],
            "submit_roles": ["*.sbatch", "*.pbs", "*.sh"],
            "preferred_submit_tool": "md_engine_*_remote_smoke / future canonical MD submit",
            "notes": "Engine-specific profiles differ for GROMACS, LAMMPS, OpenMM, and CP2K.",
        },
        "ml": {
            "engine_root": "ml",
            "input_roles": ["dataset", "features", "split_manifest", "training_config"],
            "output_roles": ["checkpoint", "metrics", "predictions", "model_registry_record"],
            "submit_roles": ["*.sbatch", "*.pbs", "*.sh"],
            "preferred_submit_tool": "future canonical ML train submit",
            "notes": "Dataset/model lineage must stay explicit; large artifacts should be collected by manifest.",
        },
    }


def normalize_task_layout_engine(value: str) -> str:
    engine = value.strip().lower().replace("-", "_")
    aliases = {
        "g16": "gaussian",
        "gauss": "gaussian",
        "lammps": "md",
        "gromacs": "md",
        "openmm": "md",
        "cp2k": "md",
        "machine_learning": "ml",
        "ml_train": "ml",
    }
    engine = aliases.get(engine, engine)
    if engine == "all":
        return engine
    profiles = remote_task_engine_profiles()
    if engine not in profiles:
        raise ValueError(f"unsupported layout engine: {value}")
    return engine


def build_remote_task_layout_plan(
    *,
    engine: str,
    remote_root: str,
    project_id: str,
    campaign_id: str,
    logical_task_id: str,
    stage_id: str,
    run_id: str,
    naming_policy: str,
) -> JsonDict:
    profile = remote_task_engine_profiles()[engine]
    engine_root = str(profile["engine_root"])
    project_slug = normalize_layout_slug(project_id, policy=naming_policy)
    campaign_slug = normalize_layout_slug(campaign_id, policy=naming_policy)
    task_slug = normalize_layout_slug(logical_task_id, policy=naming_policy)
    stage_slug = normalize_layout_slug(stage_id, policy=naming_policy)
    run_slug = normalize_layout_slug(run_id, policy=naming_policy)
    base = (
        f"{remote_root.rstrip('/')}/{engine_root}/projects/"
        f"{project_slug}/{campaign_slug}/{task_slug}/{stage_slug}/{run_slug}"
    )
    directories = {
        role: f"{base}/{role}"
        for role in ["input", "submit", "logs", "output", "provenance", "scratch", "artifacts"]
    }
    return {
        "engine": engine,
        "engine_profile": profile,
        "remote_root": remote_root,
        "naming_policy": naming_policy,
        "project_id": project_id,
        "campaign_id": campaign_id,
        "logical_task_id": logical_task_id,
        "stage_id": stage_id,
        "run_id": run_id,
        "slugs": {
            "project": project_slug,
            "campaign": campaign_slug,
            "task": task_slug,
            "stage": stage_slug,
            "run": run_slug,
        },
        "plan": {
            "workdir": base,
            "engine_root": f"{remote_root.rstrip('/')}/{engine_root}",
            "project_root": f"{remote_root.rstrip('/')}/{engine_root}/projects/{project_slug}",
            "campaign_root": f"{remote_root.rstrip('/')}/{engine_root}/projects/{project_slug}/{campaign_slug}",
            "task_root": f"{remote_root.rstrip('/')}/{engine_root}/projects/{project_slug}/{campaign_slug}/{task_slug}",
            "stage_root": f"{remote_root.rstrip('/')}/{engine_root}/projects/{project_slug}/{campaign_slug}/{task_slug}/{stage_slug}",
            "run_root": base,
            "directories": directories,
            "required_directories": list(directories),
            "engine": engine,
            "engine_profile": profile,
        },
        "boundary": "path plan only; does not create directories",
        "can_promote_to_success": False,
    }


def normalize_layout_slug(value: str, *, policy: str = "snake_case") -> str:
    text = re.sub(r"[^A-Za-z0-9_-]+", "_", str(value).strip()).strip("_-")
    if not text:
        return "default"
    if policy == "kebab_case":
        return re.sub(r"[_-]+", "-", text).lower()
    if policy == "preserve":
        return text
    return re.sub(r"[_-]+", "_", text).lower()


def local_layout_inventory(workdir: Path, roles: list[str]) -> list[JsonDict]:
    return [
        {
            "role": role,
            "path": str(workdir / role),
            "exists": (workdir / role).is_dir(),
            "type": "dir",
        }
        for role in roles
    ]


def remote_layout_inventory(
    arguments: JsonDict, workdir: str, roles: list[str]
) -> tuple[list[JsonDict], JsonDict]:
    if arguments.get("fixture_stdout") is not None:
        stdout = str(arguments.get("fixture_stdout") or "")
        execution = {"status": "fixture"}
    else:
        script = "\n".join(
            [
                "set -e",
                f"workdir={quote_linux(workdir)}",
                "for role in " + " ".join(quote_linux(role) for role in roles) + "; do",
                '  path="$workdir/$role"',
                '  if [ -d "$path" ]; then printf "%s|dir|1|%s\\n" "$role" "$path"; else printf "%s|dir|0|%s\\n" "$role" "$path"; fi',
                "done",
            ]
        )
        execution = run_remote_process(
            target=normalize_remote_target(optional_string(arguments.get("target"))),
            remote_command="bash -lc " + quote_linux(script),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-task-layout-audit",
            side_effect_level="P3_remote_read",
        )
        stdout = str(execution.get("stdout") or "")
    inventory = []
    for line in stdout.splitlines():
        parts = line.split("|", 3)
        if len(parts) != 4:
            continue
        role, kind, exists, path = parts
        inventory.append({"role": role, "type": kind, "exists": exists == "1", "path": path})
    return inventory, execution


def build_remote_task_layout_manifest(plan: JsonDict, ticket: JsonDict) -> JsonDict:
    return {
        "schema_version": "chem_compute_remote_task_layout.v1",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "engine": plan["engine"],
        "remote_root": plan["remote_root"],
        "workdir": plan["plan"]["workdir"],
        "identity": {
            "project_id": plan["project_id"],
            "campaign_id": plan["campaign_id"],
            "logical_task_id": plan["logical_task_id"],
            "stage_id": plan["stage_id"],
            "run_id": plan["run_id"],
        },
        "directories": plan["plan"]["directories"],
        "engine_profile": plan["plan"]["engine_profile"],
        "authorization": ticket,
        "scheduler_completed": False,
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def remote_submit_gaussian_slurm(arguments: JsonDict) -> JsonDict:
    return remote_submit_gaussian_job(arguments, scheduler="slurm")


def remote_submit_gaussian_pbs(arguments: JsonDict) -> JsonDict:
    return remote_submit_gaussian_job(arguments, scheduler="pbs")


def remote_submit_gaussian_job(arguments: JsonDict, *, scheduler: str) -> JsonDict:
    ticket = validate_gaussian_authorization(arguments, action=f"submit_{scheduler}")
    if ticket.get("status") != "authorized":
        return gaussian_remote_boundary(
            {
                "blockers": ["authorization_ticket_required"],
                "authorization": ticket,
                "scheduler": scheduler,
                "side_effect_level": "P5_remote_scheduler_write",
            },
            status="BLOCK",
            side_effect_level="P5_remote_scheduler_write",
        )
    backend = str(arguments.get("backend") or "remote").lower()
    workdir = str(arguments["workdir"])
    input_file = str(arguments["input_file"])
    job_name = str(arguments.get("job_name") or Path(input_file).stem)
    module = str(arguments.get("module") or "Gaussian/16.A03")
    executable = str(arguments.get("executable") or "g16")
    scratch_root = str(arguments.get("scratch_root") or "$HOME/gaussian_scratch")
    script_path = str(
        arguments.get("script_path")
        or ("gaussian.sbatch" if scheduler == "slurm" else "gaussian.pbs")
    )
    resource_contract = validate_gaussian_resource_contract(arguments.get("resources"))
    if resource_contract["status"] != "PASS":
        return gaussian_remote_boundary(
            {
                "blockers": ["resource_contract_failed", *resource_contract.get("blockers", [])],
                "resource_contract": resource_contract,
                "authorization": ticket,
                "scheduler": scheduler,
            },
            status="BLOCK",
            side_effect_level="P5_remote_scheduler_write",
        )
    runtime = build_gaussian_submit_runtime(
        arguments,
        {"candidates": [{"cpus": dict(arguments.get("resources") or {}).get("cpus_per_task", 1)}]},
        family=normalize_gaussian_task_family(str(arguments.get("task_family") or "sp")),
    )
    normalized_resources = dict(resource_contract.get("resources") or {})
    partition = str(
        normalized_resources.get("partition") or arguments.get("partition") or "compute"
    )
    node = str(
        arguments.get("node")
        or arguments.get("nodelist")
        or normalized_resources.get("nodelist")
        or ""
    )
    dry_run = bool(arguments.get("dry_run") or arguments.get("render_only"))
    if backend == "local":
        work = Path(workdir).resolve()
        if not (work / input_file).exists():
            return gaussian_remote_boundary(
                {"blockers": ["missing_input"], "input_file": str(work / input_file)},
                status="BLOCK",
                side_effect_level="P5_remote_scheduler_write",
            )
        script_text = gaussian_scheduler_script(
            scheduler=scheduler,
            job_name=job_name,
            module=module,
            input_file=input_file,
            runtime=runtime,
            partition=partition,
            node=node,
            executable=executable,
            scratch_root=scratch_root,
        )
        command_preview = (
            build_gaussian_sbatch_command(
                workdir=str(work),
                script_path=str(work / script_path),
                node=node,
                partition=partition,
                runtime=runtime,
                job_name=job_name,
            )
            if scheduler == "slurm"
            else f"qsub {work / script_path}"
        )
        if dry_run:
            return gaussian_remote_boundary(
                {
                    "scheduler": scheduler,
                    "backend": backend,
                    "workdir": str(work),
                    "script_path": str(work / script_path),
                    "resource_contract": resource_contract,
                    "runtime": runtime,
                    "submission": {
                        "command_preview": command_preview,
                        "script_path": str(work / script_path),
                        "script_text": script_text,
                    },
                    "authorization": ticket,
                    "dry_run": True,
                },
                status="dry_run",
                scheduler_completed=False,
                side_effect_level="P0_readonly",
            )
        script = work / script_path
        write_text_lf(script, script_text)
        result = run_process(
            command=[
                "powershell",
                "-NoProfile",
                "-Command",
                "Write-Output 'Submitted batch job LOCAL-GAUSSIAN-SMOKE'",
            ],
            workdir=str(work),
            timeout_seconds=int(arguments.get("timeout_seconds") or 60),
            expected_outputs=[str(script)],
            tool_id=f"local-gaussian-{scheduler}-submit",
            env_id="local",
            side_effect_level="P5_remote_scheduler_write",
            qualification_boundary="authorized local Gaussian scheduler fixture submission",
        )
        return gaussian_remote_boundary(
            {
                "scheduler": scheduler,
                "backend": backend,
                "workdir": str(work),
                "script_path": str(script),
                "resource_contract": resource_contract,
                "runtime": runtime,
                "execution": result,
                "authorization": ticket,
            },
            status="submitted" if result.get("status") == "completed" else "BLOCK",
            scheduler_completed=False,
            side_effect_level="P5_remote_scheduler_write",
        )
    resolve_result = resolve_remote_shell_path(
        optional_string(arguments.get("target")),
        workdir,
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
    )
    if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
        return gaussian_remote_boundary(
            {
                "blockers": ["remote_workdir_resolution_failed"],
                "workdir": workdir,
                "resolve_result": resolve_result,
            },
            status="BLOCK",
            side_effect_level="P5_remote_scheduler_write",
        )
    resolved_workdir = str(resolve_result["path"])
    remote_script = f"{resolved_workdir.rstrip('/')}/{script_path}"
    submit_command = "sbatch" if scheduler == "slurm" else "qsub"
    body = gaussian_scheduler_script(
        scheduler=scheduler,
        job_name=job_name,
        module=module,
        input_file=input_file,
        runtime=runtime,
        partition=partition,
        node=node,
        executable=executable,
        scratch_root=scratch_root,
    )
    submit_line = (
        build_gaussian_sbatch_command(
            workdir=resolved_workdir,
            script_path=remote_script,
            node=node,
            partition=partition,
            runtime=runtime,
            job_name=job_name,
        )
        if scheduler == "slurm" and node
        else f"{submit_command} {quote_linux(remote_script)}"
    )
    if dry_run:
        return gaussian_remote_boundary(
            {
                "scheduler": scheduler,
                "backend": backend,
                "workdir": resolved_workdir,
                "requested_workdir": workdir,
                "script_path": remote_script,
                "resource_contract": resource_contract,
                "runtime": runtime,
                "submission": {
                    "command_preview": submit_line,
                    "script_path": remote_script,
                    "script_text": body,
                },
                "authorization": ticket,
                "dry_run": True,
            },
            status="dry_run",
            scheduler_completed=False,
            side_effect_level="P0_readonly",
        )
    command = "\n".join(
        [
            "set -e",
            f"cd {quote_linux(resolved_workdir)}",
            f"cat > {quote_linux(remote_script)} <<'EOF'",
            body,
            "EOF",
            submit_line,
        ]
    )
    result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id=f"remote-gaussian-{scheduler}-submit",
        side_effect_level="P5_remote_scheduler_write",
    )
    job_id_match = re.search(r"(?:Submitted batch job|^|\s)(\d+)", str(result.get("stdout") or ""))
    return gaussian_remote_boundary(
        {
            "scheduler": scheduler,
            "backend": backend,
            "workdir": resolved_workdir,
            "requested_workdir": workdir,
            "script_path": remote_script,
            "job_id": job_id_match.group(1) if job_id_match else None,
            "resource_contract": resource_contract,
            "runtime": runtime,
            "submission": {"command_preview": submit_line, "script_path": remote_script},
            "execution": result,
            "authorization": ticket,
        },
        status="submitted" if result.get("status") == "completed" else "BLOCK",
        scheduler_completed=False,
        side_effect_level="P5_remote_scheduler_write",
    )


def gaussian_recovery_action_admission(
    arguments: JsonDict,
    *,
    authorization: JsonDict,
    workdir: str,
) -> tuple[RecoveryProposalReceipt | None, RecoveryActionDecision | None, tuple[str, ...]]:
    raw_proposal = arguments.get("recovery_proposal")
    marked_recovery = bool(
        raw_proposal
        or arguments.get("supersedes_job_ids")
        or optional_string(arguments.get("recovery_reason"))
    )
    if not marked_recovery:
        return None, None, ()

    blockers: list[str] = []
    try:
        proposal = RecoveryProposalReceipt.model_validate(raw_proposal)
    except (TypeError, ValueError):
        return None, None, ("recovery_proposal_required_or_invalid",)

    authorization_ref = optional_string(arguments.get("recovery_authorization_ref"))
    if authorization.get("status") != "authorized" or authorization_ref != authorization.get(
        "ticket_path"
    ):
        blockers.append("recovery_authorization_must_match_submit_ticket")
    isolated_scope = optional_string(arguments.get("recovery_isolated_scope"))
    new_attempt_id = optional_string(arguments.get("recovery_new_attempt_id"))
    prior_attempt_ids = tuple(
        str(attempt_id) for attempt_id in arguments.get("recovery_prior_attempt_ids") or ()
    )
    if isolated_scope != workdir:
        blockers.append("recovery_scope_must_match_workdir")
    if not new_attempt_id or posixpath.basename(workdir.rstrip("/")) != new_attempt_id:
        blockers.append("recovery_workdir_must_be_new_attempt_scope")
    if not prior_attempt_ids or proposal.parent_attempt_id not in prior_attempt_ids:
        blockers.append("recovery_prior_attempt_lineage_required")
    for name in ("recovery_attempts_used", "recovery_corrections_used"):
        if type(arguments.get(name)) is not int:
            blockers.append(f"{name}_required")

    decision = evaluate_recovery_action(
        proposal,
        authorization_ref=authorization_ref,
        isolated_scope=isolated_scope,
        parent_state=str(arguments.get("recovery_parent_state") or "unknown"),
        dependency_states=tuple(
            str(state) for state in arguments.get("recovery_dependency_states") or ()
        ),
        failure_snapshot_id=optional_string(arguments.get("recovery_snapshot_id")),
        failure_snapshot_sha256=optional_string(arguments.get("recovery_snapshot_sha256")),
        snapshot_fresh=arguments.get("recovery_snapshot_fresh") is True,
        attempts_used=(
            arguments["recovery_attempts_used"]
            if type(arguments.get("recovery_attempts_used")) is int
            else proposal.attempts_used
        ),
        corrections_used=(
            arguments["recovery_corrections_used"]
            if type(arguments.get("recovery_corrections_used")) is int
            else proposal.corrections_used
        ),
        new_attempt_id=new_attempt_id,
        prior_attempt_ids=prior_attempt_ids,
        parent_task_id=optional_string(arguments.get("recovery_parent_task_id")),
        parent_run_id=optional_string(arguments.get("recovery_parent_run_id")),
        parent_attempt_id=optional_string(arguments.get("recovery_parent_attempt_id")),
    )
    blockers.extend(decision.blockers)
    return proposal, decision, tuple(dict.fromkeys(blockers))


def gaussian_recovery_attempt_receipt(
    *,
    proposal: RecoveryProposalReceipt,
    decision: RecoveryActionDecision,
    logical_task_id: str,
    input_sha256: str,
    input_hash_source: str,
    argv: str,
    paths: Mapping[str, str],
    scheduler_job_id: str | None,
    stdout: str,
    stderr: str,
    exit_code: int | None,
) -> RecoveryAttemptReceipt:
    return RecoveryAttemptReceipt(
        attempt_id=str(decision.new_attempt_id),
        parent_task_id=str(proposal.parent_task_id),
        parent_run_id=str(proposal.parent_run_id),
        previous_attempt_id=str(proposal.parent_attempt_id),
        task_id=logical_task_id,
        input_sha256=input_sha256,
        input_hash_source=input_hash_source,  # type: ignore[arg-type]
        argv=tuple(shlex.split(argv)),
        paths=dict(paths),
        scheduler_job_id=scheduler_job_id,
        stdout=stdout,
        stderr=stderr,
        exit_code=exit_code,
        cleanup_status="not_requested",
        authorization_ref=str(decision.authorization_ref),
        isolated_scope=str(decision.isolated_scope),
        output_hash_status="pending",
    )


def remote_submit_canonical_gaussian_task(arguments: JsonDict) -> JsonDict:
    raw_backend = arguments.get("backend", "remote")
    backend = normalize_remote_submit_backend(raw_backend)
    if backend is None:
        return gaussian_remote_boundary(
            {
                "failure_class": "backend_invalid",
                "backend": raw_backend if isinstance(raw_backend, str) else None,
                "blockers": ["backend_must_be_local_remote_or_supported_alias"],
                "remote_preflight_performed": False,
                "remote_mutation_performed": False,
            },
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    target = normalize_remote_target(optional_string(arguments.get("target")))
    raw_workdir = str(arguments["workdir"])
    uses_role_layout = bool(arguments.get("stage_id") or arguments.get("run_id"))
    logical_task_id = optional_string(arguments.get("logical_task_id")) or path_basename(
        raw_workdir
    )
    family = normalize_gaussian_task_family(optional_string(arguments.get("task_family")) or "sp")
    script_name = optional_string(arguments.get("script_name")) or (
        "submit/chem_compute_gaussian_submit.sbatch"
        if uses_role_layout
        else "chem_compute_gaussian_submit.sbatch"
    )
    provenance_name = optional_string(arguments.get("provenance_name")) or (
        "provenance/chem_compute_gaussian_provenance.json"
        if uses_role_layout
        else "chem_compute_gaussian_provenance.json"
    )
    authorization = validate_gaussian_authorization(arguments, action="submit_canonical_slurm")
    if backend != "local" and authorization.get("status") != "authorized":
        return gaussian_remote_boundary(
            {
                "backend": backend,
                "target": target,
                "workdir": raw_workdir,
                "logical_task_id": logical_task_id,
                "task_family": family,
                "preflight": {
                    "status": "BLOCK",
                    "backend": backend,
                    "target": target,
                    "workdir": raw_workdir,
                    "reason": "authorization_required_before_remote_preflight",
                    "blockers": ["authorization_ticket_required"],
                },
                "node_strategy": {
                    "status": "blocked",
                    "reason": "authorization_required_before_node_selection",
                    "blockers": ["authorization_ticket_required"],
                },
                "authorization": authorization,
                "resource_contract": validate_gaussian_resource_contract(
                    arguments.get("resources")
                ),
                "active_conflict": {
                    "status": "SKIP",
                    "reason": "authorization_required_before_remote_queue_inspection",
                    "blockers": [],
                },
                "link0_check": {
                    "status": "SKIP",
                    "reason": "authorization_required_before_input_inspection",
                    "blockers": [],
                },
                "module_preflight": {
                    "status": "SKIP",
                    "reason": "authorization_required_before_remote_module_probe",
                    "blockers": [],
                },
                "job_id": None,
                "remote_mutation_performed": False,
                "blockers": ["authorization_ticket_required"],
            },
            status="BLOCK",
            side_effect_level="P5_remote_scheduler_write",
        )
    recovery_proposal, recovery_action, recovery_blockers = gaussian_recovery_action_admission(
        arguments,
        authorization=authorization,
        workdir=raw_workdir,
    )
    if recovery_blockers:
        return gaussian_remote_boundary(
            {
                "backend": backend,
                "target": target,
                "workdir": raw_workdir,
                "logical_task_id": logical_task_id,
                "authorization": authorization,
                "recovery_action": (
                    recovery_action.model_dump(mode="json") if recovery_action else None
                ),
                "recovery_proposal_id": (
                    recovery_proposal.proposal_id if recovery_proposal else None
                ),
                "remote_preflight_performed": False,
                "remote_mutation_performed": False,
                "blockers": list(recovery_blockers),
            },
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    lineage_preflight = gaussian_recovery_ledger_preflight(
        arguments, backend=backend, target=target, authorization=authorization
    )
    if lineage_preflight.get("status") == "BLOCK":
        return gaussian_remote_boundary(
            {
                "backend": backend,
                "target": target,
                "workdir": raw_workdir,
                "job_id": None,
                "remote_mutation_performed": False,
                "recovery_lineage": lineage_preflight,
                "blockers": ["recovery_ledger_preflight_failed"],
            },
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    try:
        preflight = build_gaussian_submit_preflight(
            arguments,
            backend=backend,
            target=target,
            workdir=raw_workdir,
            logical_task_id=logical_task_id,
            family=family,
            require_input_sha256=recovery_action is not None,
        )
    except Exception as exc:
        preflight = {
            "status": "BLOCK",
            "backend": backend,
            "target": target,
            "workdir": raw_workdir,
            "blockers": ["preflight_exception"],
            "failure_class": type(exc).__name__,
            "error": str(exc),
        }
    try:
        node_strategy = select_gaussian_submit_node(
            arguments, backend=backend, target=target, family=family
        )
    except Exception as exc:
        node_strategy = {
            "status": "blocked",
            "blockers": ["node_selection_exception"],
            "failure_class": type(exc).__name__,
            "error": str(exc),
        }
    blockers: list[str] = []
    if preflight["status"] != "PASS":
        blockers.append("preflight_failed")
    if node_strategy["status"] != "ok":
        blockers.append("node_selection_failed")
    if authorization.get("status") != "authorized":
        blockers.append("authorization_ticket_required")
    resource_contract = validate_gaussian_resource_contract(arguments.get("resources"))
    if resource_contract["status"] != "PASS":
        blockers.append("resource_contract_failed")
    active_conflict = gaussian_active_workdir_conflict(
        arguments,
        backend=backend,
        target=target,
        resolved_workdir=str(preflight.get("resolved_workdir") or raw_workdir),
    )
    if active_conflict["status"] != "PASS":
        blockers.append("active_workdir_conflict")
    runtime = (
        build_gaussian_submit_runtime(arguments, node_strategy, family=family)
        if node_strategy.get("status") == "ok"
        else {}
    )
    if uses_role_layout:
        requested_resources = dict(arguments.get("resources") or {})
        if not requested_resources.get("output"):
            runtime["output"] = "logs/gaussian.%j.out"
        if not requested_resources.get("error"):
            runtime["error"] = "logs/gaussian.%j.err"
    link0_check = (
        gaussian_link0_resource_check(
            arguments,
            backend=backend,
            target=target,
            workdir=str(preflight.get("resolved_workdir") or raw_workdir),
            input_file=optional_string(preflight.get("input_file")),
            runtime=runtime,
        )
        if preflight.get("status") == "PASS" and runtime
        else {
            "status": "SKIP",
            "reason": "preflight_or_runtime_unavailable",
            "blockers": [],
        }
    )
    if link0_check["status"] != "PASS":
        blockers.append("link0_resource_mismatch")
    module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
    executable = optional_string(arguments.get("executable")) or "g16"
    module_preflight = gaussian_module_preflight_check(
        arguments,
        backend=backend,
        target=target,
        module=module,
        executable=executable,
    )
    if module_preflight["status"] == "BLOCK":
        blockers.append("module_preflight_failed")
    if blockers:
        return gaussian_remote_boundary(
            {
                "backend": backend,
                "target": target,
                "workdir": raw_workdir,
                "logical_task_id": logical_task_id,
                "task_family": family,
                "preflight": preflight,
                "node_strategy": node_strategy,
                "authorization": authorization,
                "resource_contract": resource_contract,
                "active_conflict": active_conflict,
                "link0_check": link0_check,
                "module_preflight": module_preflight,
                "job_id": None,
                "blockers": blockers,
            },
            status="BLOCK",
            side_effect_level="P5_remote_scheduler_write",
        )
    input_file = str(preflight["input_file"])
    log_file = gaussian_log_name(input_file)
    if uses_role_layout:
        log_file = f"logs/{Path(log_file).name}"
    script_text = render_gaussian_slurm_script(
        workdir=preflight["resolved_workdir"],
        input_file=input_file,
        log_file=log_file,
        job_name=logical_task_id,
        partition=str(node_strategy["partition"]),
        node=str(node_strategy["node"]),
        runtime=runtime,
        module=module,
        executable=executable,
        scratch_root=optional_string(arguments.get("scratch_root")) or "$HOME/gaussian_scratch",
        checkpoint_output_dir="output" if uses_role_layout else None,
    )
    submitted_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    provenance = build_gaussian_submit_provenance(
        arguments,
        logical_task_id=logical_task_id,
        family=family,
        input_file=input_file,
        runtime=runtime,
        node=str(node_strategy["node"]),
        partition=str(node_strategy["partition"]),
        submitted_at=submitted_at,
        job_id=None,
    )
    if bool(arguments.get("dry_run") or arguments.get("render_only")):
        preview_workdir = (
            str(Path(raw_workdir).resolve())
            if backend == "local"
            else str(preflight["resolved_workdir"])
        )
        preview_script_path = (
            str(Path(preview_workdir) / script_name)
            if backend == "local"
            else f"{preview_workdir.rstrip('/')}/{script_name}"
        )
        preview_provenance_path = (
            str(Path(preview_workdir) / provenance_name)
            if backend == "local"
            else f"{preview_workdir.rstrip('/')}/{provenance_name}"
        )
        response_payload = compact_gaussian_submit_payload(
            arguments,
            {
                "backend": backend,
                "target": target,
                "workdir": preview_workdir,
                "requested_workdir": raw_workdir,
                "logical_task_id": logical_task_id,
                "task_family": family,
                "input_file": input_file,
                "job_id": None,
                "node": node_strategy["node"],
                "partition": node_strategy["partition"],
                "runtime": runtime,
                "preflight": preflight,
                "node_strategy": node_strategy,
                "authorization": authorization,
                "resource_contract": resource_contract,
                "active_conflict": active_conflict,
                "link0_check": link0_check,
                "module_preflight": module_preflight,
                "submission": {
                    "script_path": preview_script_path,
                    "command_preview": build_gaussian_sbatch_command(
                        workdir=preview_workdir,
                        script_path=preview_script_path,
                        node=str(node_strategy["node"]),
                        partition=str(node_strategy["partition"]),
                        runtime=runtime,
                        job_name=logical_task_id,
                    ),
                    "script_text": script_text,
                },
                "provenance": provenance,
                "provenance_path": preview_provenance_path,
                "recovery_action": (
                    recovery_action.model_dump(mode="json") if recovery_action else None
                ),
                "recovery_proposal_id": (
                    recovery_proposal.proposal_id if recovery_proposal else None
                ),
                "remote_mutation_performed": False,
                "blockers": [],
            },
        )
        return gaussian_remote_boundary(
            response_payload,
            status="dry_run",
            scheduler_completed=False,
            side_effect_level="P0_readonly",
        )
    if backend == "local":
        workdir = Path(raw_workdir).resolve()
        script_path = workdir / script_name
        provenance_path = workdir / provenance_name
        script_path.parent.mkdir(parents=True, exist_ok=True)
        provenance_path.parent.mkdir(parents=True, exist_ok=True)
        write_text_lf(script_path, script_text)
        stdout = str(
            arguments.get("fixture_sbatch_stdout") or "Submitted batch job LOCAL-G16-SMOKE"
        )
        job_id = parse_scheduler_submit_job_id(stdout) or "LOCAL-G16-SMOKE"
        provenance["job_id"] = job_id
        write_text_lf(provenance_path, json.dumps(provenance, indent=2))
        lineage_execution = write_gaussian_recovery_lineage(
            arguments,
            backend=backend,
            target=target,
            replacement_job_id=job_id,
            provenance=provenance,
            ledger_preflight=lineage_preflight,
        )
        recovery_attempt = None
        if recovery_proposal and recovery_action:
            recovery_attempt = gaussian_recovery_attempt_receipt(
                proposal=recovery_proposal,
                decision=recovery_action,
                logical_task_id=logical_task_id,
                input_sha256=str(preflight["input_sha256"]),
                input_hash_source=str(preflight["input_hash_source"]),
                argv=build_gaussian_sbatch_command(
                    workdir=str(workdir),
                    script_path=str(script_path),
                    node=str(node_strategy["node"]),
                    partition=str(node_strategy["partition"]),
                    runtime=runtime,
                    job_name=logical_task_id,
                ),
                paths={
                    "workdir": str(workdir),
                    "input": str(workdir / input_file),
                    "script": str(script_path),
                    "provenance": str(provenance_path),
                },
                scheduler_job_id=job_id,
                stdout=stdout,
                stderr="",
                exit_code=0,
            )
        post_submit = (
            gaussian_post_submit_verification(
                arguments,
                target=target,
                job_id=job_id,
                workdir=str(workdir),
                script_path=str(script_path),
                node=str(node_strategy["node"]),
                partition=str(node_strategy["partition"]),
                runtime=runtime,
            )
            if arguments.get("fixture_scontrol_stdout") is not None
            else {"status": "SKIP", "reason": "local_fixture_without_scontrol", "blockers": []}
        )
        submit_blockers = []
        if post_submit.get("status") not in {"PASS", "SKIP"}:
            submit_blockers = ["post_submit_verification_failed", *post_submit.get("blockers", [])]
        if lineage_execution.get("status") not in {"ok", "SKIP"}:
            submit_blockers.append("recovery_lineage_write_failed")
        status = "REVIEW" if submit_blockers else "submitted"
        response_payload = compact_gaussian_submit_payload(
            arguments,
            {
                "backend": backend,
                "target": target,
                "workdir": str(workdir),
                "logical_task_id": logical_task_id,
                "task_family": family,
                "input_file": input_file,
                "job_id": job_id,
                "node": node_strategy["node"],
                "partition": node_strategy["partition"],
                "runtime": runtime,
                "preflight": preflight,
                "node_strategy": node_strategy,
                "authorization": authorization,
                "resource_contract": resource_contract,
                "active_conflict": active_conflict,
                "link0_check": link0_check,
                "module_preflight": module_preflight,
                "submission": {
                    "script_path": str(script_path),
                    "command_preview": build_gaussian_sbatch_command(
                        workdir=str(workdir),
                        script_path=str(script_path),
                        node=str(node_strategy["node"]),
                        partition=str(node_strategy["partition"]),
                        runtime=runtime,
                        job_name=logical_task_id,
                    ),
                    "execution": {
                        "status": "completed",
                        "stdout": stdout,
                        "stderr": "",
                        "tool_id": "local-gaussian-canonical-submit-fixture",
                        "side_effect_level": "P5_remote_scheduler_write",
                    },
                },
                "provenance": provenance,
                "provenance_path": str(provenance_path),
                "recovery_lineage": lineage_execution,
                "recovery_action": (
                    recovery_action.model_dump(mode="json") if recovery_action else None
                ),
                "recovery_attempt_receipt": (
                    recovery_attempt.model_dump(mode="json") if recovery_attempt else None
                ),
                "post_submit_verification": post_submit,
                "blockers": submit_blockers,
            },
        )
        return gaussian_remote_boundary(
            response_payload,
            status=status,
            scheduler_completed=False,
            side_effect_level="P5_remote_scheduler_write",
        )
    remote_script_path = f"{preflight['resolved_workdir'].rstrip('/')}/{script_name}"
    remote_provenance_path = f"{preflight['resolved_workdir'].rstrip('/')}/{provenance_name}"
    submit_command = build_gaussian_sbatch_command(
        workdir=str(preflight["resolved_workdir"]),
        script_path=remote_script_path,
        node=str(node_strategy["node"]),
        partition=str(node_strategy["partition"]),
        runtime=runtime,
        job_name=logical_task_id,
    )
    command = "\n".join(
        [
            "set -euo pipefail",
            f"cd {quote_linux(str(preflight['resolved_workdir']))}",
            f"cat > {quote_linux(remote_script_path)} <<'SBATCH'",
            script_text,
            "SBATCH",
            f"cat > {quote_linux(remote_provenance_path)} <<'JSON'",
            json.dumps(provenance, indent=2),
            "JSON",
            submit_command,
        ]
    )
    if arguments.get("fixture_sbatch_stdout") is not None:
        result = {
            "status": "completed",
            "stdout": str(arguments.get("fixture_sbatch_stdout") or ""),
            "stderr": "",
            "tool_id": "remote-gaussian-canonical-submit-fixture",
            "side_effect_level": "P5_remote_scheduler_write",
            "command_preview": "bash -lc " + quote_linux(command),
        }
    else:
        result = run_remote_process(
            target=target,
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-gaussian-canonical-submit",
            side_effect_level="P5_remote_scheduler_write",
        )
    job_id = parse_scheduler_submit_job_id(str(result.get("stdout") or ""))
    if job_id:
        if arguments.get("fixture_sbatch_stdout") is not None:
            update_result = {
                "status": "completed",
                "tool_id": "remote-gaussian-provenance-update-fixture",
            }
        else:
            update_result = write_remote_gaussian_provenance_job_id(
                target=target,
                provenance_path=remote_provenance_path,
                job_id=job_id,
                timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            )
        post_submit = gaussian_post_submit_verification(
            arguments,
            target=target,
            job_id=job_id,
            workdir=str(preflight["resolved_workdir"]),
            script_path=remote_script_path,
            node=str(node_strategy["node"]),
            partition=str(node_strategy["partition"]),
            runtime=runtime,
        )
    else:
        update_result = {"status": "skipped", "reason": "job_id_missing"}
        post_submit = {"status": "SKIP", "reason": "job_id_missing", "blockers": []}
    lineage_execution = (
        write_gaussian_recovery_lineage(
            arguments,
            backend=backend,
            target=target,
            replacement_job_id=job_id,
            provenance=provenance | {"job_id": job_id},
            ledger_preflight=lineage_preflight,
        )
        if job_id
        else {"status": "SKIP", "reason": "job_id_missing"}
    )
    recovery_attempt = None
    if recovery_proposal and recovery_action and job_id:
        recovery_attempt = gaussian_recovery_attempt_receipt(
            proposal=recovery_proposal,
            decision=recovery_action,
            logical_task_id=logical_task_id,
            input_sha256=str(preflight["input_sha256"]),
            input_hash_source=str(preflight["input_hash_source"]),
            argv=submit_command,
            paths={
                "workdir": str(preflight["resolved_workdir"]),
                "input": f"{preflight['resolved_workdir'].rstrip('/')}/{input_file}",
                "script": remote_script_path,
                "provenance": remote_provenance_path,
            },
            scheduler_job_id=job_id,
            stdout=str(result.get("stdout") or ""),
            stderr=str(result.get("stderr") or ""),
            exit_code=0 if result.get("status") == "completed" else None,
        )
    status = "submitted" if result.get("status") == "completed" and job_id else "BLOCK"
    post_submit_blockers = list(post_submit.get("blockers") or [])
    if status == "submitted" and post_submit.get("status") != "PASS":
        status = "REVIEW"
    if job_id and lineage_execution.get("status") not in {"ok", "SKIP"}:
        status = "REVIEW"
        post_submit_blockers.append("recovery_lineage_write_failed")
    response_payload = compact_gaussian_submit_payload(
        arguments,
        {
            "backend": backend,
            "target": target,
            "workdir": str(preflight["resolved_workdir"]),
            "requested_workdir": raw_workdir,
            "logical_task_id": logical_task_id,
            "task_family": family,
            "input_file": input_file,
            "job_id": job_id,
            "node": node_strategy["node"],
            "partition": node_strategy["partition"],
            "runtime": runtime,
            "preflight": preflight,
            "node_strategy": node_strategy,
            "authorization": authorization,
            "resource_contract": resource_contract,
            "active_conflict": active_conflict,
            "link0_check": link0_check,
            "module_preflight": module_preflight,
            "submission": {
                "script_path": remote_script_path,
                "command_preview": submit_command,
                "execution": result,
            },
            "provenance": provenance | {"job_id": job_id},
            "provenance_path": remote_provenance_path,
            "provenance_execution": update_result,
            "recovery_lineage": lineage_execution,
            "recovery_action": (
                recovery_action.model_dump(mode="json") if recovery_action else None
            ),
            "recovery_attempt_receipt": (
                recovery_attempt.model_dump(mode="json") if recovery_attempt else None
            ),
            "post_submit_verification": post_submit,
            "blockers": []
            if status == "submitted"
            else (
                [
                    *(
                        ["post_submit_verification_failed"]
                        if post_submit.get("status") != "PASS"
                        else []
                    ),
                    *post_submit_blockers,
                ]
                if job_id
                else ["scheduler_submit_failed"]
            ),
        },
    )
    return gaussian_remote_boundary(
        response_payload,
        status=status,
        scheduler_completed=False,
        side_effect_level="P5_remote_scheduler_write",
    )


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


def remote_gaussian_adapt_node_resume_package(arguments: JsonDict) -> JsonDict:
    package_path = Path(str(arguments["package_path"])).resolve()
    if not package_path.is_file():
        return gaussian_remote_boundary(
            {"blockers": ["package_path_missing"], "package_path": str(package_path)},
            status="BLOCK",
            side_effect_level="P2_local_file_write",
        )
    source_root = package_path.parent
    output_dir = Path(
        str(arguments.get("output_dir") or source_root / "node_class_variants")
    ).resolve()
    overwrite = bool(arguments.get("overwrite"))
    manifest_glob = str(arguments.get("manifest_glob") or "manifests/*.dry_run_manifest.json")
    node_classes = [
        str(item) for item in arguments.get("node_classes") or ["48", "52", "64", "104"]
    ]
    resources_by_class = gaussian_node_resource_catalog(arguments.get("resources_by_class"))
    try:
        package_payload = json.loads(package_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return gaussian_remote_boundary(
            {
                "blockers": ["package_json_invalid"],
                "package_path": str(package_path),
                "error": str(exc),
            },
            status="BLOCK",
            side_effect_level="P2_local_file_write",
        )
    manifest_paths = sorted(source_root.glob(manifest_glob))
    outputs = []
    for node_class in node_classes:
        if node_class not in resources_by_class:
            outputs.append(
                {
                    "node_class": node_class,
                    "status": "BLOCK",
                    "blockers": ["unknown_node_class"],
                }
            )
            continue
        resources = resources_by_class[node_class]
        variant_dir = output_dir / f"{node_class}core"
        if variant_dir.exists() and any(variant_dir.iterdir()) and not overwrite:
            outputs.append(
                {
                    "node_class": node_class,
                    "status": "BLOCK",
                    "blockers": ["variant_exists"],
                    "variant_dir": str(variant_dir),
                }
            )
            continue
        variant_dir.mkdir(parents=True, exist_ok=True)
        adapted_package = adapt_gaussian_resource_payload(package_payload, resources)
        adapted_package = inject_gaussian_resource_provenance(
            adapted_package,
            node_class=node_class,
            resources=resources,
            source_path=package_path,
        )
        variant_package_path = variant_dir / package_path.name
        write_text_lf(variant_package_path, json.dumps(adapted_package, indent=2))
        adapted_manifests = []
        for manifest_path in manifest_paths:
            relative = manifest_path.relative_to(source_root)
            target_path = variant_dir / relative
            target_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                manifest_payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                shutil.copy2(manifest_path, target_path)
                adapted_manifests.append(
                    {
                        "source": str(manifest_path),
                        "path": str(target_path),
                        "status": "copied_unparsed",
                    }
                )
                continue
            adapted_manifest = adapt_gaussian_resource_payload(manifest_payload, resources)
            adapted_manifest = inject_gaussian_resource_provenance(
                adapted_manifest,
                node_class=node_class,
                resources=resources,
                source_path=manifest_path,
            )
            write_text_lf(target_path, json.dumps(adapted_manifest, indent=2))
            adapted_manifests.append(
                {"source": str(manifest_path), "path": str(target_path), "status": "adapted"}
            )
        provenance_path = variant_dir / "gaussian_node_resource_adaptation_provenance.json"
        provenance = {
            "schema_version": "chem_compute_gaussian_node_resource_adaptation.v1",
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "node_class": node_class,
            "resources": resources,
            "source_package": str(package_path),
            "variant_package": str(variant_package_path),
            "manifest_glob": manifest_glob,
            "adapted_manifests": adapted_manifests,
            "scheduler_completed": False,
            "gaussian_normal_termination": None,
            "scientific_gate_status": "unknown",
            "publication_ready": False,
            "can_promote_to_success": False,
        }
        write_text_lf(provenance_path, json.dumps(provenance, indent=2))
        outputs.append(
            {
                "node_class": node_class,
                "status": "ok",
                "resources": resources,
                "variant_dir": str(variant_dir),
                "package_path": str(variant_package_path),
                "manifest_count": len(adapted_manifests),
                "provenance_path": str(provenance_path),
            }
        )
    overall_status = (
        "ok" if outputs and all(item["status"] == "ok" for item in outputs) else "BLOCK"
    )
    return gaussian_remote_boundary(
        {
            "package_path": str(package_path),
            "output_dir": str(output_dir),
            "node_classes": node_classes,
            "outputs": outputs,
            "blockers": [] if overall_status == "ok" else ["one_or_more_variants_failed"],
        },
        status=overall_status,
        scheduler_completed=False,
        side_effect_level="P2_local_file_write",
    )


def remote_gaussian_status(arguments: JsonDict) -> JsonDict:
    remote_cluster_handlers = get_remote_cluster_handlers()
    if arguments.get("fixture_stdout"):
        rows = remote_cluster_handlers.parse_squeue_rows(str(arguments["fixture_stdout"]))
        return gaussian_remote_boundary(
            {"jobs": rows, "execution": {"status": "fixture"}},
            status="ok",
            scheduler_completed=None,
            side_effect_level="P3_remote_probe",
        )
    job_ids = [str(job_id) for job_id in arguments.get("job_ids") or []]
    if job_ids:
        return remote_cluster_handlers.remote_job_detail(arguments)
    job_name = optional_string(arguments.get("job_name"))
    args = ["-h", "-o", "%i|%P|%j|%u|%T|%M|%D|%R|%Z"]
    if job_name:
        args.extend(["--name", job_name])
    result = remote_scheduler(
        {
            "target": arguments.get("target"),
            "scheduler_command": "squeue",
            "args": args,
            "timeout_seconds": arguments.get("timeout_seconds") or 120,
        }
    )
    jobs = remote_cluster_handlers.parse_squeue_rows(str(result.get("stdout") or ""))
    return gaussian_remote_boundary(
        {"jobs": jobs, "execution": result},
        status="ok" if result.get("status") == "completed" else "BLOCK",
        scheduler_completed=None,
        side_effect_level="P3_remote_probe",
    )


def remote_gaussian_tail_log(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    lines = int(arguments.get("lines") or 200)
    log_path = str(arguments["log_path"])
    if backend == "local":
        path = Path(log_path).resolve()
        if not path.exists():
            return gaussian_remote_boundary(
                {"blockers": ["missing_input"], "log_path": str(path)},
                status="BLOCK",
                side_effect_level="P0_readonly",
            )
        text_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
        return gaussian_remote_boundary(
            {"log_path": str(path), "lines": text_lines},
            status="ok",
            side_effect_level="P0_readonly",
        )
    result = remote_tail_file(arguments | {"path": log_path, "lines": lines})
    return gaussian_remote_boundary(
        {
            "log_path": log_path,
            "execution": result,
            "lines": str(result.get("stdout") or "").splitlines(),
        },
        status="ok" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P3_remote_read",
    )


def remote_cancel_own_gaussian_job(arguments: JsonDict) -> JsonDict:
    scheduler = str(arguments.get("scheduler") or "slurm").lower()
    command = "scancel" if scheduler == "slurm" else "qdel"
    resources = dict(arguments.get("resources") or {})
    result = remote_scheduler(
        {
            "target": arguments.get("target"),
            "scheduler_command": command,
            "args": [str(arguments["job_id"])],
            "workdir": arguments.get("remote_workdir"),
            "timeout_seconds": arguments.get("timeout_seconds") or 120,
            "resources": resources,
            "authorization_ticket": arguments.get("authorization_ticket"),
            "authorization_ticket_path": arguments.get("authorization_ticket_path"),
        }
    )
    return gaussian_remote_boundary(
        {
            "scheduler": scheduler,
            "job_id": str(arguments["job_id"]),
            "execution": result,
            "authorization": result.get("authorization"),
            "blockers": list(result.get("blockers") or []),
        },
        status="cancelled" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P5_remote_scheduler_write",
    )


def remote_gaussian_cleanup_scratch(arguments: JsonDict) -> JsonDict:
    ticket = validate_gaussian_authorization(arguments, action="cleanup_scratch")
    scratch_path = str(arguments["scratch_path"])
    if ticket.get("status") != "authorized":
        return gaussian_remote_boundary(
            {
                "blockers": ["authorization_ticket_required"],
                "scratch_path": scratch_path,
                "authorization": ticket,
            },
            status="BLOCK",
            side_effect_level="P5_remote_file_delete",
        )
    resolve_result = resolve_remote_shell_path(
        optional_string(arguments.get("target")),
        scratch_path,
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
    )
    if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
        return gaussian_remote_boundary(
            {
                "blockers": ["remote_scratch_path_resolution_failed"],
                "scratch_path": scratch_path,
                "resolve_result": resolve_result,
            },
            status="BLOCK",
            side_effect_level="P5_remote_file_delete",
        )
    resolved_scratch_path = str(resolve_result["path"])
    if (
        not resolved_scratch_path.startswith(("/tmp/", "/scratch/", "/home/"))
        or len(resolved_scratch_path) < 8
    ):
        return gaussian_remote_boundary(
            {"blockers": ["unsafe_scratch_path"], "scratch_path": resolved_scratch_path},
            status="BLOCK",
            side_effect_level="P5_remote_file_delete",
        )
    command = f"test -d {quote_linux(resolved_scratch_path)} && rm -rf -- {quote_linux(resolved_scratch_path)}"
    result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-gaussian-cleanup-scratch",
        side_effect_level="P5_remote_file_delete",
    )
    return gaussian_remote_boundary(
        {
            "scratch_path": resolved_scratch_path,
            "requested_scratch_path": scratch_path,
            "execution": result,
            "authorization": ticket,
        },
        status="ok" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P5_remote_file_delete",
    )


def remote_gaussian_module_probe(arguments: JsonDict) -> JsonDict:
    module = str(arguments.get("module") or "Gaussian/16.A03")
    utilities = [
        str(item)
        for item in arguments.get("utilities") or ["g16", "formchk", "cubegen", "chkchk", "newzmat"]
    ]
    command = gaussian_module_probe_command(module=module, utilities=utilities)
    result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-gaussian-module-probe",
        side_effect_level="P3_remote_probe",
    )
    probe = parse_gaussian_module_probe(result, utilities=utilities)
    return gaussian_remote_boundary(
        {
            "module": module,
            **probe,
            "execution": result,
            "can_promote_to_claim_evidence": False,
            "claim_release_performed": False,
        },
        status="ok" if probe["probe_status"] == "probe_ok" else "BLOCK",
        side_effect_level="P3_remote_probe",
    )


def remote_gaussian_scratch_check(arguments: JsonDict) -> JsonDict:
    scratch_path = str(arguments.get("scratch_path") or "$GAUSS_SCRDIR")
    command = "\n".join(
        [
            "set -euo pipefail",
            f"scratch={quote_linux(scratch_path)}",
            'scratch="${scratch/#\\$HOME/$HOME}"',
            'scratch="${scratch/#\\~/$HOME}"',
            'scratch="${scratch//\\$USER/$USER}"',
            'test -d "$scratch"',
            'df -h "$scratch"',
            'test -w "$scratch"',
            'printf "\\nresolved_scratch=%s\\n" "$scratch"',
        ]
    )
    result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-gaussian-scratch-check",
        side_effect_level="P3_remote_probe",
    )
    return gaussian_remote_boundary(
        {"scratch_path": scratch_path, "execution": result},
        status="ok" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P3_remote_probe",
    )


def remote_rehome_own_pending_gaussian_job(arguments: JsonDict) -> JsonDict:
    job_id = str(arguments["job_id"])
    target_node = str(arguments["target_node"])
    target_partition = str(arguments["target_partition"])
    dry_run = bool(arguments.get("dry_run", True))
    if arguments.get("fixture_job_detail_stdout") is not None:
        jobs = parse_rehome_scontrol_jobs(str(arguments.get("fixture_job_detail_stdout") or ""))
    else:
        detail = get_remote_cluster_handlers().remote_job_detail(
            {
                "target": arguments.get("target"),
                "job_ids": [job_id],
                "timeout_seconds": arguments.get("timeout_seconds", 60),
            }
        )
        jobs = list(detail.get("jobs") or [])
    job = next(
        (item for item in jobs if str(item.get("job_id") or item.get("JobId")) == job_id), {}
    )
    state = str(job.get("state") or job.get("JobState") or "").upper()
    blockers: list[str] = []
    if not job:
        blockers.append("job_detail_missing")
    if state and state != "PENDING":
        blockers.append("job_not_pending")
    plan = {
        "old_job_id": job_id,
        "target_node": target_node,
        "target_partition": target_partition,
        "supersedes_job_ids": [job_id],
        "scheduler_actions": [
            {"action": "verify_owner_and_pending", "job_id": job_id},
            {"action": "scancel", "job_id": job_id},
            {
                "action": "resubmit",
                "partition": target_partition,
                "nodelist": target_node,
                "same_workdir": job.get("workdir") or job.get("WorkDir"),
            },
        ],
        "dry_run": dry_run,
    }
    return gaussian_remote_boundary(
        {
            "job": job,
            "plan": plan,
            "blockers": blockers,
            "status_detail": "planned" if not blockers else "blocked",
        },
        status="planned" if not blockers else "BLOCK",
        side_effect_level="P0_readonly" if dry_run else "P5_remote_scheduler_write",
    )


def parse_rehome_scontrol_jobs(stdout: str) -> list[JsonDict]:
    jobs: list[JsonDict] = []
    for line in stdout.splitlines():
        if "JobId=" not in line:
            continue
        fields = dict(re.findall(r"([A-Za-z][A-Za-z0-9_]+)=([^=\s]+)", line))
        if fields:
            if "JobId" in fields:
                fields["job_id"] = fields["JobId"]
            if "JobState" in fields:
                fields["state"] = fields["JobState"]
            if "WorkDir" in fields:
                fields["workdir"] = fields["WorkDir"]
            jobs.append(fields)
    return jobs


def build_gaussian_submit_preflight(
    arguments: JsonDict,
    *,
    backend: str,
    target: str,
    workdir: str,
    logical_task_id: str,
    family: str,
    require_input_sha256: bool = False,
) -> JsonDict:
    canonical = gaussian_canonical_directory_check(
        workdir=workdir,
        logical_task_id=logical_task_id,
        naming_policy=optional_string(arguments.get("naming_policy")) or "auto",
        stage_id=optional_string(arguments.get("stage_id")),
        run_id=optional_string(arguments.get("run_id")),
    )
    if backend == "local":
        local_workdir = Path(workdir).resolve()
        input_file = optional_string(arguments.get("input_file")) or discover_local_gaussian_input(
            local_workdir
        )
        blockers = []
        input_sha256 = None
        input_hash_source = None
        if not local_workdir.exists():
            blockers.append("workdir_missing")
        if not input_file:
            blockers.append("gaussian_input_missing")
        elif (
            not (local_workdir / input_file).is_file()
            or (local_workdir / input_file).stat().st_size <= 0
        ):
            blockers.append("gaussian_input_empty_or_missing")
        elif require_input_sha256:
            input_path = (local_workdir / input_file).resolve()
            if not input_path.is_relative_to(local_workdir):
                blockers.append("gaussian_input_outside_workdir")
            else:
                input_sha256 = file_sha256(input_path)
                input_hash_source = "local_verified"
        if canonical["status"] != "PASS":
            blockers.append("canonical_directory_invalid")
        return {
            "status": "PASS" if not blockers else "BLOCK",
            "backend": backend,
            "workdir": str(local_workdir),
            "resolved_workdir": str(local_workdir),
            "input_file": input_file,
            "task_family": family,
            "canonical_directory": canonical,
            "blockers": blockers,
            "input_sha256": input_sha256,
            "input_hash_source": input_hash_source,
            "checks": ["workdir_exists", "input_file_exists", "canonical_directory"],
        }
    input_file = optional_string(arguments.get("input_file"))
    if input_file:
        probe_script = "\n".join(
            [
                f"workdir={quote_linux(workdir)}",
                'workdir="${workdir/#\\$HOME/$HOME}"',
                'workdir="${workdir/#\\~/$HOME}"',
                'workdir="${workdir//\\$USER/$USER}"',
                'printf "__WORKDIR__|%s\\n" "$workdir"',
                f'test -d "$workdir" && test -s "$workdir"/{quote_linux(input_file)}',
            ]
        )
        if require_input_sha256:
            probe_script += "\n" + "\n".join(
                [
                    f'input_path="$workdir"/{quote_linux(input_file)}',
                    'printf "__INPUT_SHA256__|%s\\n" "$(sha256sum -- "$input_path" | awk \'{print $1}\')"',
                ]
            )
    else:
        probe_script = "\n".join(
            [
                f"workdir={quote_linux(workdir)}",
                'workdir="${workdir/#\\$HOME/$HOME}"',
                'workdir="${workdir/#\\~/$HOME}"',
                'workdir="${workdir//\\$USER/$USER}"',
                'printf "__WORKDIR__|%s\\n" "$workdir"',
                'test -d "$workdir"',
                'find "$workdir" -maxdepth 1 -type f \\( -name "*.gjf" -o -name "*.com" \\) -printf "%f\\n" | sort | head -n 1',
            ]
        )
    if arguments.get("fixture_preflight_stdout") is not None:
        fixture_stdout = str(arguments.get("fixture_preflight_stdout") or "")
        if require_input_sha256 and arguments.get("fixture_recovery_input_sha256"):
            fixture_stdout += (
                "\n__INPUT_SHA256__|"
                + str(arguments.get("fixture_recovery_input_sha256"))
                + "\n"
            )
        result = {
            "status": "completed",
            "stdout": fixture_stdout,
            "stderr": "",
            "tool_id": "remote-gaussian-canonical-preflight-fixture",
            "side_effect_level": "P3_remote_read",
        }
    else:
        result = run_remote_process(
            target=target,
            remote_command="bash -lc " + quote_linux(probe_script),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-gaussian-canonical-preflight",
            side_effect_level="P3_remote_read",
        )
    stdout = str(result.get("stdout") or "")
    resolved = parse_marker(stdout, "__WORKDIR__") or workdir
    discovered = input_file or first_gaussian_input_from_stdout(stdout)
    input_sha256 = parse_marker(stdout, "__INPUT_SHA256__") if require_input_sha256 else None
    blockers = []
    if result.get("status") != "completed":
        blockers.append("remote_input_probe_failed")
    if not discovered:
        blockers.append("gaussian_input_missing")
    if canonical["status"] != "PASS":
        blockers.append("canonical_directory_invalid")
    if require_input_sha256 and (
        not input_sha256 or re.fullmatch(r"[0-9a-fA-F]{64}", input_sha256) is None
    ):
        blockers.append("gaussian_input_sha256_missing_or_invalid")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "backend": backend,
        "target": target,
        "workdir": workdir,
        "resolved_workdir": resolved,
        "input_file": discovered,
        "task_family": family,
        "canonical_directory": canonical,
        "execution": result,
        "blockers": blockers,
        "input_sha256": input_sha256.lower() if input_sha256 else None,
        "input_hash_source": (
            "fixture_observed"
            if arguments.get("fixture_preflight_stdout") is not None
            else "remote_verified"
        )
        if require_input_sha256 and input_sha256
        else None,
        "checks": ["remote_workdir_exists", "input_file_exists", "canonical_directory"],
    }


def gaussian_canonical_directory_check(
    *,
    workdir: str,
    logical_task_id: str,
    naming_policy: str,
    stage_id: str | None = None,
    run_id: str | None = None,
) -> JsonDict:
    actual = path_basename(workdir)
    policy = naming_policy.lower().strip()
    if policy == "campaign_logical_task_stage_run":
        return gaussian_layout_canonical_directory_check(
            workdir=workdir,
            logical_task_id=logical_task_id,
            stage_id=stage_id,
            run_id=run_id,
        )
    if policy == "auto" and (stage_id or run_id):
        layout = gaussian_layout_canonical_directory_check(
            workdir=workdir,
            logical_task_id=logical_task_id,
            stage_id=stage_id,
            run_id=run_id,
        )
        if layout["status"] == "PASS":
            return layout
    expected = gaussian_canonical_name(logical_task_id, policy)
    if policy in {"preserve", "none"}:
        expected = actual
    if policy == "auto":
        expected = gaussian_canonical_name(logical_task_id, infer_gaussian_naming_policy(actual))
    is_canonical = actual == expected
    return {
        "status": "PASS" if is_canonical else "BLOCK",
        "naming_policy": policy,
        "actual_name": actual,
        "expected_name": expected,
        "is_canonical": is_canonical,
        "findings": [] if is_canonical else ["gaussian_noncanonical_workdir_name"],
    }


def gaussian_layout_canonical_directory_check(
    *, workdir: str, logical_task_id: str, stage_id: str | None, run_id: str | None
) -> JsonDict:
    parts = [part for part in re.split(r"[/\\]+", workdir.rstrip("/\\")) if part]
    task_slug = normalize_layout_slug(logical_task_id)
    expected_stage = normalize_layout_slug(stage_id or parts[-2] if len(parts) >= 2 else "default")
    expected_run = normalize_layout_slug(run_id or parts[-1] if parts else "default")
    actual_task = parts[-3] if len(parts) >= 3 else None
    actual_stage = parts[-2] if len(parts) >= 2 else None
    actual_run = parts[-1] if parts else None
    is_canonical = (
        actual_task == task_slug and actual_stage == expected_stage and actual_run == expected_run
    )
    return {
        "status": "PASS" if is_canonical else "BLOCK",
        "naming_policy": "campaign_logical_task_stage_run",
        "actual_name": actual_run,
        "expected_name": expected_run,
        "actual_task_name": actual_task,
        "expected_task_name": task_slug,
        "actual_stage_name": actual_stage,
        "expected_stage_name": expected_stage,
        "is_canonical": is_canonical,
        "findings": [] if is_canonical else ["gaussian_noncanonical_layout_workdir"],
    }


def infer_gaussian_naming_policy(name: str) -> str:
    if "_" in name and "-" not in name:
        return "snake_case"
    if "-" in name and "_" not in name:
        return "kebab_case"
    return "preserve"


def gaussian_canonical_name(value: str, policy: str) -> str:
    text = re.sub(r"[^A-Za-z0-9_-]+", "_", value.strip()).strip("_-")
    if policy == "kebab_case":
        return re.sub(r"[_-]+", "-", text).lower()
    if policy == "snake_case":
        return re.sub(r"[_-]+", "_", text).lower()
    return text or value


def discover_local_gaussian_input(workdir: Path) -> str | None:
    if not workdir.exists():
        return None
    candidates = sorted(
        [path.name for path in workdir.iterdir() if path.suffix.lower() in {".gjf", ".com"}]
    )
    return candidates[0] if candidates else None


def first_gaussian_input_from_stdout(stdout: str) -> str | None:
    for line in stdout.splitlines():
        stripped = line.strip()
        if stripped.lower().endswith((".gjf", ".com")):
            return stripped
    return None


def validate_gaussian_resource_contract(resources_value: object) -> JsonDict:
    if resources_value is None:
        return {
            "status": "PASS",
            "resources": {},
            "consumed_fields": [],
            "blockers": [],
        }
    if not isinstance(resources_value, dict):
        return {
            "status": "BLOCK",
            "blockers": ["resources_must_be_object"],
            "received_type": type(resources_value).__name__,
        }
    allowed = {
        "nodes",
        "ntasks",
        "cpus_per_task",
        "cpus",
        "nprocshared",
        "slurm_allocated_cpus",
        "gaussian_nprocshared",
        "mem",
        "memory",
        "mem_per_cpu",
        "walltime",
        "time",
        "partition",
        "nodelist",
        "node",
        "req_node_list",
        "exclusive",
        "account",
        "qos",
        "constraint",
        "reservation",
        "dependency",
        "gres",
        "licenses",
        "mail_user",
        "mail_type",
        "export",
        "nice",
        "comment",
        "output",
        "error",
    }
    normalized_resources = dict(resources_value)
    requested_node = optional_string(
        resources_value.get("nodelist")
        or resources_value.get("req_node_list")
        or resources_value.get("node")
    )
    if requested_node:
        normalized_resources["nodelist"] = requested_node
    unknown = sorted(str(key) for key in resources_value if str(key) not in allowed)
    blockers = ["unknown_resource_fields"] if unknown else []
    warnings: list[str] = []
    if resources_value.get("mem") and resources_value.get("memory"):
        mem_a = str(resources_value["mem"]).strip()
        mem_b = str(resources_value["memory"]).strip()
        mem_a_mb = parse_memory_to_mb(mem_a)
        mem_b_mb = parse_memory_to_mb(mem_b)
        if mem_a_mb is not None and mem_b_mb is not None and mem_a_mb == mem_b_mb:
            normalized_resources["memory"] = mem_b
            normalized_resources["mem"] = mem_a
            warnings.append("equivalent_memory_aliases_normalized")
        elif mem_a != mem_b:
            blockers.append("conflicting_memory_aliases")
    if (resources_value.get("mem") or resources_value.get("memory")) and resources_value.get(
        "mem_per_cpu"
    ):
        blockers.append("conflicting_memory_modes")
    cpus = positive_int(resources_value.get("cpus_per_task"), default=0)
    slurm_cpus = positive_int(resources_value.get("slurm_allocated_cpus"), default=0)
    if slurm_cpus:
        cpus = slurm_cpus
    nproc = positive_int(resources_value.get("nprocshared"), default=0)
    gaussian_nproc = positive_int(resources_value.get("gaussian_nprocshared"), default=0)
    if nproc and gaussian_nproc and nproc != gaussian_nproc:
        blockers.append("conflicting_nprocshared_aliases")
    if gaussian_nproc:
        nproc = gaussian_nproc
    if cpus and nproc and nproc > cpus:
        blockers.append("nprocshared_exceeds_cpus_per_task")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "resources": normalized_resources,
        "consumed_fields": sorted(str(key) for key in normalized_resources if str(key) in allowed),
        "unknown_fields": unknown,
        "warnings": warnings,
        "blockers": blockers,
    }


def parse_marker(stdout: str, marker: str) -> str | None:
    prefix = marker + "|"
    for line in stdout.splitlines():
        if line.startswith(prefix):
            return line.split("|", 1)[1].strip()
    return None


def select_gaussian_submit_node(
    arguments: JsonDict, *, backend: str, target: str, family: str
) -> JsonDict:
    resource_policy = gaussian_submit_resource_policy(family)
    authorized_nodes = [str(node) for node in arguments.get("authorized_nodes") or [] if str(node)]
    if not authorized_nodes:
        return {
            "status": "blocked",
            "blockers": ["authorized_nodes_required"],
            "reason": "Gaussian submission requires an explicit authorized node whitelist",
            "resource_policy": resource_policy,
        }
    node_rows, queue_rows, execution = collect_gaussian_scheduler_snapshot(
        arguments, backend, target
    )
    authorized = set(authorized_nodes)
    active_by_node: dict[str, int] = {}
    for job in queue_rows:
        state = str(job.get("state") or "").upper()
        if state not in {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING"}:
            continue
        for node in authorized:
            if node in str(job.get("reason") or "") or node in str(job.get("workdir") or ""):
                active_by_node[node] = active_by_node.get(node, 0) + 1
    candidates = []
    queue_allowed = bool(arguments.get("queue_allowed") or arguments.get("allow_pending"))
    for row in node_rows:
        node = str(row.get("node") or "")
        if node not in authorized:
            continue
        state = str(row.get("state") or "").lower()
        if any(blocked in state for blocked in ["down", "drain", "fail"]):
            continue
        if "alloc" in state and not queue_allowed:
            continue
        cpus = positive_int(row.get("cpus"), default=0)
        state_score = 0 if "idle" in state else 1 if "mix" in state else 2
        if "alloc" in state:
            state_score = 3
        queue_penalty = active_by_node.get(node, 0)
        cpu_shortfall = max(0, int(resource_policy["min_cpus"]) - cpus)
        eligible_partitions = [
            str(partition)
            for partition in (row.get("eligible_partitions") or row.get("partitions") or [])
            if str(partition).strip()
        ]
        fixture_partition = str(row.get("reason") or "").strip()
        if (
            not eligible_partitions
            and fixture_partition
            and fixture_partition.lower() not in {"none", "(null)"}
        ):
            eligible_partitions = [fixture_partition]
        candidates.append(
            {
                "node": node,
                "state": state,
                "cpus": cpus,
                "cpu_state": row.get("cpu_state"),
                "eligible_partitions": eligible_partitions,
                "active_jobs": queue_penalty,
                "cpu_shortfall": cpu_shortfall,
                "score": state_score * 10000 + queue_penalty * 1000 + cpu_shortfall * 500 - cpus,
            }
        )
    if not candidates:
        if queue_allowed:
            fallback_node = authorized_nodes[0]
            resources = dict(arguments.get("resources") or {})
            cpus = positive_int(
                resources.get("slurm_allocated_cpus")
                or resources.get("cpus_per_task")
                or resources.get("cpus"),
                default=positive_int(resources.get("gaussian_nprocshared"), default=0),
            )
            selected = {
                "node": fallback_node,
                "state": "queue_allowed",
                "cpus": cpus,
                "cpu_state": None,
                "active_jobs": active_by_node.get(fallback_node, 0),
                "cpu_shortfall": max(0, int(resource_policy["min_cpus"]) - cpus),
                "score": 999999,
            }
            partition = select_gaussian_partition(arguments, selected, resource_policy)
            return {
                "status": "ok",
                "node": fallback_node,
                "partition": partition,
                "authorized_nodes": authorized_nodes,
                "candidates": [selected],
                "resource_policy": resource_policy,
                "execution": execution,
                "queue_allowed": True,
                "pending_submission": True,
                "reason": "selected authorized node for explicit Slurm queue submission",
            }
        return {
            "status": "blocked",
            "blockers": ["no_authorized_idle_or_mixed_node"],
            "authorized_nodes": authorized_nodes,
            "nodes": node_rows,
            "queue": queue_rows,
            "execution": execution,
            "resource_policy": resource_policy,
        }
    selected = sorted(candidates, key=lambda row: (row["score"], str(row["node"])))[0]
    partition = select_gaussian_partition(arguments, selected, resource_policy)
    return {
        "status": "ok",
        "node": selected["node"],
        "partition": partition,
        "authorized_nodes": authorized_nodes,
        "candidates": candidates,
        "resource_policy": resource_policy,
        "queue_allowed": queue_allowed,
        "pending_submission": "alloc" in str(selected.get("state") or ""),
        "execution": execution,
        "reason": (
            f"selected {selected['node']} because it is {selected['state']} within the "
            f"authorized whitelist with {selected['active_jobs']} active queued jobs; "
            f"{family} policy priority is {resource_policy['priority_class']}"
        ),
    }


def collect_gaussian_scheduler_snapshot(
    arguments: JsonDict, backend: str, target: str
) -> tuple[list[JsonDict], list[JsonDict], JsonDict]:
    handlers = get_remote_cluster_handlers()
    if arguments.get("fixture_sinfo_stdout") is not None:
        nodes = handlers.parse_sinfo_rows(str(arguments.get("fixture_sinfo_stdout") or ""))
        jobs = handlers.parse_squeue_rows(str(arguments.get("fixture_squeue_stdout") or ""))
        return nodes, jobs, {"status": "fixture"}
    if backend != "remote":
        return [], [], {"status": "missing_fixture"}
    node_payload = handlers.remote_node_status({"target": target})
    queue_payload = handlers.remote_slurm_queue({"target": target})
    return (
        list(node_payload.get("nodes") or []),
        list(queue_payload.get("jobs") or []),
        {"node_status": node_payload.get("execution"), "queue": queue_payload.get("execution")},
    )


def gaussian_submit_resource_policy(family: str) -> JsonDict:
    policies: dict[str, JsonDict] = {
        "sp": {"priority_class": "standard", "default_walltime": "04:00:00", "min_cpus": 16},
        "opt": {"priority_class": "standard", "default_walltime": "12:00:00", "min_cpus": 32},
        "freq": {"priority_class": "standard", "default_walltime": "08:00:00", "min_cpus": 32},
        "opt_freq": {"priority_class": "expensive", "default_walltime": "24:00:00", "min_cpus": 32},
        "ts": {"priority_class": "expensive", "default_walltime": "24:00:00", "min_cpus": 32},
        "irc": {"priority_class": "expensive", "default_walltime": "24:00:00", "min_cpus": 32},
        "scan": {"priority_class": "expensive", "default_walltime": "24:00:00", "min_cpus": 32},
        "td_dft": {"priority_class": "standard", "default_walltime": "12:00:00", "min_cpus": 32},
        "oniom": {"priority_class": "expensive", "default_walltime": "36:00:00", "min_cpus": 32},
    }
    policy = dict(policies.get(family, policies["opt"]))
    policy["family"] = family
    policy["partition_preferences"] = ["104cores", "64cores", "52cores2", "52cores1", "compute"]
    return policy


def normalize_gaussian_task_family(value: str) -> str:
    normalized = value.strip().lower().replace("-", "_")
    aliases = {"single_point": "sp", "optfreq": "opt_freq", "td-dft": "td_dft"}
    return aliases.get(normalized, normalized)


def select_gaussian_partition(arguments: JsonDict, selected: JsonDict, policy: JsonDict) -> str:
    resources = dict(arguments.get("resources") or {})
    eligible = [
        str(partition) for partition in selected.get("eligible_partitions") or [] if str(partition)
    ]
    if resources.get("partition"):
        requested = str(resources["partition"])
        if eligible and requested not in eligible:
            raise ValueError(
                f"selected node {selected.get('node')} is not eligible for partition {requested}"
            )
        return requested
    candidates = [str(partition) for partition in arguments.get("partition_candidates") or []]
    if candidates:
        if eligible:
            for candidate in candidates:
                if candidate in eligible:
                    return candidate
            raise ValueError(
                f"selected node {selected.get('node')} has no requested eligible partition"
            )
        return candidates[0]
    for partition in policy["partition_preferences"]:
        if partition in eligible:
            return partition
    cpus = positive_int(selected.get("cpus"), default=0)
    for partition in policy["partition_preferences"]:
        if partition == "104cores" and cpus >= 104:
            return partition
        if partition == "64cores" and cpus >= 64:
            return partition
        if partition.startswith("52cores") and cpus >= 52:
            return partition
    return "compute"


def gaussian_active_workdir_conflict(
    arguments: JsonDict, *, backend: str, target: str, resolved_workdir: str
) -> JsonDict:
    if backend not in {"remote", "local"}:
        return {"status": "PASS", "blockers": [], "reason": "unsupported_backend_skipped"}
    _, queue_rows, execution = collect_gaussian_scheduler_snapshot(arguments, backend, target)
    if execution.get("status") == "missing_fixture":
        return {"status": "PASS", "blockers": [], "execution": execution}
    active_states = {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING"}
    normalized = normalize_remote_path_text(resolved_workdir)
    conflicts = [
        job
        for job in queue_rows
        if str(job.get("state") or "").upper() in active_states
        and normalize_remote_path_text(str(job.get("workdir") or "")) == normalized
    ]
    status_ok = not conflicts and execution_status_ok(execution)
    blockers = []
    if conflicts:
        blockers.append("active_job_for_workdir")
    if not execution_status_ok(execution):
        blockers.append("queue_snapshot_unavailable")
    return {
        "status": "PASS" if status_ok else "BLOCK",
        "workdir": resolved_workdir,
        "conflicts": conflicts,
        "execution": execution,
        "blockers": blockers,
    }


def normalize_remote_path_text(value: str) -> str:
    return value.strip().rstrip("/")


def execution_status_ok(execution: JsonDict) -> bool:
    if execution.get("status") in {"fixture", "completed", "ok"}:
        return True
    return all(
        isinstance(item, dict) and item.get("status") in {"fixture", "completed", "ok"}
        for item in execution.get("results") or []
    )


def build_gaussian_submit_runtime(
    arguments: JsonDict, node_strategy: JsonDict, *, family: str
) -> JsonDict:
    resources = dict(arguments.get("resources") or {})
    policy = gaussian_submit_resource_policy(family)
    cpus = positive_int((node_strategy.get("candidates") or [{}])[0].get("cpus"), default=32)
    cpus_per_task = positive_int(resources.get("slurm_allocated_cpus"), default=0)
    if cpus_per_task <= 0:
        cpus_per_task = positive_int(resources.get("cpus_per_task"), default=0)
    if cpus_per_task <= 0:
        cpus_per_task = positive_int(resources.get("cpus"), default=cpus)
    nprocshared = positive_int(resources.get("gaussian_nprocshared"), default=0)
    if nprocshared <= 0:
        nprocshared = positive_int(resources.get("nprocshared"), default=cpus_per_task)
    return {
        "nodes": positive_int(resources.get("nodes"), default=1),
        "ntasks": positive_int(resources.get("ntasks"), default=1),
        "cpus_per_task": cpus_per_task,
        "walltime": str(
            resources.get("walltime") or resources.get("time") or policy["default_walltime"]
        ),
        "nodelist": optional_string(
            resources.get("nodelist") or resources.get("req_node_list") or resources.get("node")
        ),
        "memory": str(resources.get("memory") or resources.get("mem") or ""),
        "mem_per_cpu": str(resources.get("mem_per_cpu") or ""),
        "exclusive": bool(resources.get("exclusive", False)),
        "nprocshared": nprocshared,
        "partition": optional_string(resources.get("partition")),
        "account": optional_string(resources.get("account")),
        "qos": optional_string(resources.get("qos")),
        "constraint": optional_string(resources.get("constraint")),
        "reservation": optional_string(resources.get("reservation")),
        "dependency": optional_string(resources.get("dependency")),
        "gres": optional_string(resources.get("gres")),
        "licenses": optional_string(resources.get("licenses")),
        "mail_user": optional_string(resources.get("mail_user")),
        "mail_type": optional_string(resources.get("mail_type")),
        "export": optional_string(resources.get("export")),
        "nice": resources.get("nice"),
        "comment": optional_string(resources.get("comment")),
        "output": optional_string(resources.get("output")) or "gaussian.%j.out",
        "error": optional_string(resources.get("error")) or "gaussian.%j.err",
        "resource_policy": policy,
    }


def gaussian_module_preflight_check(
    arguments: JsonDict,
    *,
    backend: str,
    target: str,
    module: str,
    executable: str,
) -> JsonDict:
    suggested_modules = gaussian_site_module_candidates(target=target, requested_module=module)
    suggested_executables = gaussian_site_executable_candidates(
        target=target, requested_executable=executable
    )
    if any(
        key in arguments
        for key in [
            "fixture_module_probe_stdout",
            "fixture_module_probe_stderr",
            "fixture_module_probe_exit_code",
        ]
    ):
        exit_code = int(arguments.get("fixture_module_probe_exit_code") or 0)
        result = {
            "status": "completed" if exit_code == 0 else "failed",
            "stdout": str(arguments.get("fixture_module_probe_stdout") or ""),
            "stderr": str(arguments.get("fixture_module_probe_stderr") or ""),
            "exit_code": exit_code,
            "tool_id": "remote-gaussian-module-preflight-fixture",
            "side_effect_level": "P3_remote_probe",
        }
    elif arguments.get("fixture_sbatch_stdout") is not None:
        return {
            "status": "SKIP",
            "reason": "fixture_submit_without_module_probe",
            "module": module,
            "executable": executable,
            "blockers": [],
        }
    elif backend == "local":
        return {
            "status": "SKIP",
            "reason": "local_backend_without_module_system",
            "module": module,
            "executable": executable,
            "blockers": [],
        }
    else:
        command = "\n".join(
            [
                "set -euo pipefail",
                f"module load {quote_linux(module)}",
                f"command -v {quote_linux(executable)}",
            ]
        )
        result = run_remote_process(
            target=target,
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-gaussian-module-preflight",
            side_effect_level="P3_remote_probe",
        )
    blockers = []
    if result.get("status") != "completed" or int(result.get("exit_code") or 0) != 0:
        blockers.append("module_load_failed")
    elif executable and not str(result.get("stdout") or "").strip():
        blockers.append("gaussian_executable_not_found")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "module": module,
        "executable": executable,
        "suggested_modules": suggested_modules,
        "suggested_executables": suggested_executables,
        "blockers": blockers,
        "execution": result,
    }


def gaussian_site_module_candidates(*, target: str, requested_module: str) -> list[str]:
    candidates = ["Gaussian/16.A03"]
    if requested_module and requested_module not in candidates:
        return candidates
    return candidates


def gaussian_site_executable_candidates(*, target: str, requested_executable: str) -> list[str]:
    candidates = ["g16", "/opt/pub/softwares/Gaussian/16.A03/g16/g16"]
    if requested_executable and requested_executable not in candidates:
        return candidates
    return candidates


def gaussian_scratch_root_shell_expr(scratch_root: str) -> str:
    text = scratch_root.strip()
    if text == "~":
        return '"$HOME"'
    for prefix in ["$HOME/", "${HOME}/", "~/"]:
        if text.startswith(prefix):
            suffix = text[len(prefix) :]
            return '"$HOME/' + suffix.replace('"', '\\"') + '"'
    return quote_linux(text)


def render_gaussian_slurm_script(
    *,
    workdir: str,
    input_file: str,
    log_file: str,
    job_name: str,
    partition: str,
    node: str,
    runtime: JsonDict,
    module: str,
    executable: str,
    scratch_root: str,
    checkpoint_output_dir: str | None = None,
) -> str:
    memory_line = [f"#SBATCH --mem={runtime['memory']}"] if runtime.get("memory") else []
    mem_per_cpu_line = (
        [f"#SBATCH --mem-per-cpu={runtime['mem_per_cpu']}"] if runtime.get("mem_per_cpu") else []
    )
    exclusive_line = ["#SBATCH --exclusive"] if runtime.get("exclusive") else []
    optional_lines = []
    for key, directive in [
        ("account", "account"),
        ("qos", "qos"),
        ("constraint", "constraint"),
        ("reservation", "reservation"),
        ("dependency", "dependency"),
        ("gres", "gres"),
        ("licenses", "licenses"),
        ("mail_user", "mail-user"),
        ("mail_type", "mail-type"),
        ("export", "export"),
        ("comment", "comment"),
    ]:
        if runtime.get(key):
            optional_lines.append(f"#SBATCH --{directive}={runtime[key]}")
    if runtime.get("nice") is not None:
        optional_lines.append(f"#SBATCH --nice={runtime['nice']}")
    finalize_lines = (
        [
            f"mkdir -p {quote_linux(checkpoint_output_dir)}",
            "finalize_gaussian() {",
            "  status=$?",
            (
                "  checkpoint_name=$(sed -n "
                "'/^[[:space:]]*%[cC][hH][kK][[:space:]]*=/{"
                "s/^[^=]*=[[:space:]]*//;p;q;}' "
                f"{quote_linux(input_file)})"
            ),
            '  case "$checkpoint_name" in',
            '    ""|/*|*/*|*..*) ;;',
            "    *)",
            '      checkpoint_path="$checkpoint_name"',
            (
                '      if [ -f "$checkpoint_path" ]; then mv -f -- "$checkpoint_path" '
                f"{quote_linux(checkpoint_output_dir.rstrip('/') + '/')}; fi"
            ),
            "      ;;",
            "  esac",
            '  rm -rf "$GAUSS_SCRDIR"',
            '  exit "$status"',
            "}",
            "trap finalize_gaussian EXIT",
        ]
        if checkpoint_output_dir
        else ["trap 'rm -rf \"$GAUSS_SCRDIR\"' EXIT"]
    )
    return "\n".join(
        [
            "#!/usr/bin/env bash",
            f"#SBATCH --job-name={job_name}",
            f"#SBATCH --partition={partition}",
            f"#SBATCH --nodes={runtime['nodes']}",
            f"#SBATCH --ntasks={runtime['ntasks']}",
            f"#SBATCH --cpus-per-task={runtime['cpus_per_task']}",
            f"#SBATCH --nodelist={node}",
            f"#SBATCH --chdir={workdir}",
            f"#SBATCH --time={runtime['walltime']}",
            *memory_line,
            *mem_per_cpu_line,
            *exclusive_line,
            *optional_lines,
            f"#SBATCH --output={runtime['output']}",
            f"#SBATCH --error={runtime['error']}",
            "set -euo pipefail",
            f"cd {quote_linux(workdir)}",
            f"test -s {quote_linux(input_file)}",
            f"module load {quote_linux(module)}",
            f"export GAUSS_SCRDIR={gaussian_scratch_root_shell_expr(scratch_root)}/$USER/$SLURM_JOB_ID",
            'mkdir -p "$GAUSS_SCRDIR"',
            *finalize_lines,
            f"{quote_linux(executable)} < {quote_linux(input_file)} > {quote_linux(log_file)}",
            "",
        ]
    )


def build_gaussian_sbatch_command(
    *,
    workdir: str,
    script_path: str,
    node: str,
    partition: str,
    runtime: JsonDict,
    job_name: str,
) -> str:
    args = [
        "sbatch",
        f"--chdir={workdir}",
        f"--nodelist={node}",
        "-p",
        partition,
        "-N",
        str(runtime["nodes"]),
        "-n",
        str(runtime["ntasks"]),
        f"--cpus-per-task={runtime['cpus_per_task']}",
    ]
    if runtime.get("memory"):
        args.append(f"--mem={runtime['memory']}")
    if runtime.get("mem_per_cpu"):
        args.append(f"--mem-per-cpu={runtime['mem_per_cpu']}")
    if runtime.get("exclusive"):
        args.append("--exclusive")
    for key, option in [
        ("account", "--account"),
        ("qos", "--qos"),
        ("constraint", "--constraint"),
        ("reservation", "--reservation"),
        ("dependency", "--dependency"),
        ("gres", "--gres"),
        ("licenses", "--licenses"),
        ("mail_user", "--mail-user"),
        ("mail_type", "--mail-type"),
        ("export", "--export"),
        ("comment", "--comment"),
    ]:
        if runtime.get(key):
            args.append(f"{option}={runtime[key]}")
    if runtime.get("nice") is not None:
        args.append(f"--nice={runtime['nice']}")
    args.extend(["-J", job_name, script_path])
    return quote_linux_args(args)


def gaussian_link0_resource_check(
    arguments: JsonDict,
    *,
    backend: str,
    target: str,
    workdir: str,
    input_file: str | None,
    runtime: JsonDict,
) -> JsonDict:
    if not input_file:
        return {"status": "BLOCK", "blockers": ["input_file_missing_for_link0_check"]}
    input_text_result = read_gaussian_input_head(
        arguments,
        backend=backend,
        target=target,
        workdir=workdir,
        input_file=input_file,
    )
    if input_text_result["status"] != "ok":
        return {
            "status": "BLOCK",
            "blockers": ["link0_input_unreadable"],
            "input_file": input_file,
            "evidence": input_text_result,
        }
    link0 = parse_gaussian_link0_directives(str(input_text_result.get("text") or ""))
    blockers = []
    warnings = []
    expected_nproc = positive_int(runtime.get("nprocshared"), default=0)
    requested_nproc = positive_int(link0.get("nprocshared"), default=0)
    if expected_nproc and requested_nproc != expected_nproc:
        blockers.append("link0_nprocshared_mismatch")
    cpus_per_task = positive_int(runtime.get("cpus_per_task"), default=0)
    if requested_nproc and cpus_per_task and requested_nproc > cpus_per_task:
        blockers.append("link0_nprocshared_exceeds_slurm_cpus")
    runtime_mem = optional_string(runtime.get("memory"))
    link0_mem = optional_string(link0.get("mem"))
    if runtime_mem:
        if not link0_mem:
            blockers.append("link0_mem_missing")
        else:
            runtime_mb = parse_memory_to_mb(runtime_mem)
            link0_mb = parse_memory_to_mb(link0_mem)
            if runtime_mb is None or link0_mb is None:
                warnings.append("memory_unit_unparsed")
            elif link0_mb > runtime_mb:
                blockers.append("link0_mem_exceeds_slurm_mem")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "input_file": input_file,
        "directives": link0,
        "expected": {
            "nprocshared": expected_nproc,
            "cpus_per_task": cpus_per_task,
            "memory": runtime_mem,
        },
        "warnings": warnings,
        "blockers": blockers,
        "evidence": input_text_result,
    }


def read_gaussian_input_head(
    arguments: JsonDict, *, backend: str, target: str, workdir: str, input_file: str
) -> JsonDict:
    if arguments.get("fixture_link0_text") is not None:
        return {
            "status": "ok",
            "backend": "fixture",
            "path": f"{workdir.rstrip('/')}/{input_file}",
            "text": str(arguments.get("fixture_link0_text") or ""),
        }
    line_count = positive_int(arguments.get("link0_head_lines"), default=80)
    if backend == "local":
        path = (Path(workdir) / input_file).resolve()
        if not path.is_file():
            return {"status": "failed", "failure_class": "input_file_missing", "path": str(path)}
        text = "\n".join(
            path.read_text(encoding="utf-8", errors="replace").splitlines()[:line_count]
        )
        return {"status": "ok", "backend": backend, "path": str(path), "text": text}
    script = "\n".join(
        [
            "set -euo pipefail",
            f"cd {quote_linux(workdir)}",
            f"test -s {quote_linux(input_file)}",
            f"sed -n '1,{line_count}p' {quote_linux(input_file)}",
        ]
    )
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(script),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-gaussian-link0-read",
        side_effect_level="P3_remote_read",
    )
    if result.get("status") != "completed":
        return {
            "status": "failed",
            "backend": backend,
            "failure_class": "remote_input_read_failed",
            "execution": result,
        }
    return {
        "status": "ok",
        "backend": backend,
        "path": f"{workdir.rstrip('/')}/{input_file}",
        "text": str(result.get("stdout") or ""),
        "execution": result,
    }


def parse_gaussian_link0_directives(text: str) -> JsonDict:
    directives: JsonDict = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("%"):
            continue
        match = re.match(r"%\s*([A-Za-z0-9_]+)\s*=\s*(.+?)\s*$", stripped)
        if not match:
            continue
        key = match.group(1).strip().lower()
        value = match.group(2).strip()
        if key in {"nprocshared", "nprocs", "nproc"}:
            directives["nprocshared"] = value
        elif key == "mem":
            directives["mem"] = value
        else:
            directives[key] = value
    return directives


def parse_memory_to_mb(value: str) -> int | None:
    text = value.strip().replace(" ", "")
    match = re.fullmatch(r"(?i)(\d+(?:\.\d+)?)([KMGT]?)(?:I?B)?", text)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).upper() or "M"
    multipliers = {"K": 1 / 1024, "M": 1, "G": 1024, "T": 1024 * 1024}
    return int(amount * multipliers[unit])


def gaussian_post_submit_verification(
    arguments: JsonDict,
    *,
    target: str,
    job_id: str,
    workdir: str,
    script_path: str,
    node: str,
    partition: str,
    runtime: JsonDict,
) -> JsonDict:
    detail = gaussian_job_detail_snapshot(
        arguments,
        target=target,
        job_id=job_id,
    )
    if detail["status"] != "ok":
        return {
            "status": "BLOCK",
            "blockers": ["job_detail_unavailable"],
            "job_id": job_id,
            "job_detail": detail,
        }
    jobs = list(detail.get("jobs") or [])
    if not jobs:
        return {
            "status": "BLOCK",
            "blockers": ["job_detail_missing"],
            "job_id": job_id,
            "job_detail": detail,
        }
    job = jobs[0]
    blockers = []
    if normalize_remote_path_text(str(job.get("WorkDir") or "")) != normalize_remote_path_text(
        workdir
    ):
        blockers.append("post_submit_workdir_mismatch")
    if normalize_remote_path_text(str(job.get("Command") or "")) != normalize_remote_path_text(
        script_path
    ):
        blockers.append("post_submit_command_mismatch")
    if str(job.get("Partition") or "") != partition:
        blockers.append("post_submit_partition_mismatch")
    job_state = str(job.get("JobState") or "").upper()
    node_list = str(job.get("NodeList") or "")
    node_unassigned = node_list.strip().lower() in {"", "(null)", "null", "none", "n/a"}
    if node and job_state == "PENDING" and node_unassigned:
        requested_nodes = str(job.get("ReqNodeList") or "")
        requested_unassigned = requested_nodes.strip().lower() in {
            "",
            "(null)",
            "null",
            "none",
            "n/a",
        }
        if not requested_unassigned and node not in requested_nodes:
            blockers.append("post_submit_requested_node_mismatch")
    elif node and node not in node_list:
        blockers.append("post_submit_node_mismatch")
    if not slurm_num_nodes_matches(job.get("NumNodes"), runtime.get("nodes")):
        blockers.append("post_submit_num_nodes_mismatch")
    if positive_int(job.get("NumTasks"), default=0) != positive_int(
        runtime.get("ntasks"), default=1
    ):
        blockers.append("post_submit_num_tasks_mismatch")
    expected_num_cpus = positive_int(runtime.get("ntasks"), default=1) * positive_int(
        runtime.get("cpus_per_task"), default=0
    )
    actual_num_cpus = positive_int(job.get("NumCPUs"), default=0)
    min_cpus_node = positive_int(job.get("MinCPUsNode"), default=0)
    pending_cpu_request_matches = (
        job_state == "PENDING"
        and node_unassigned
        and min_cpus_node == positive_int(runtime.get("cpus_per_task"), default=0)
    )
    if actual_num_cpus != expected_num_cpus and not pending_cpu_request_matches:
        blockers.append("post_submit_num_cpus_mismatch")
    if runtime.get("exclusive") and str(job.get("OverSubscribe") or "").upper() in {"OK", "YES"}:
        blockers.append("post_submit_exclusive_not_enforced")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "job_id": job_id,
        "expected": {
            "WorkDir": workdir,
            "Command": script_path,
            "Partition": partition,
            "NodeList": node,
            "NumNodes": runtime.get("nodes"),
            "NumTasks": runtime.get("ntasks"),
            "NumCPUs": expected_num_cpus,
            "exclusive": bool(runtime.get("exclusive")),
        },
        "actual": job,
        "blockers": blockers,
        "job_detail": detail,
    }


def slurm_num_nodes_matches(actual: object, expected: object) -> bool:
    expected_nodes = positive_int(expected, default=1)
    text = str(actual or "").strip()
    if positive_int(text, default=0) == expected_nodes:
        return True
    match = re.fullmatch(r"(\d+)-(\d+)", text)
    if not match:
        return False
    minimum = int(match.group(1))
    maximum = int(match.group(2))
    return minimum <= expected_nodes <= maximum


def gaussian_job_detail_snapshot(arguments: JsonDict, *, target: str, job_id: str) -> JsonDict:
    fixture_stdout = arguments.get("fixture_scontrol_stdout")
    if fixture_stdout is not None:
        handlers = get_remote_cluster_handlers()
        return {
            "status": "ok",
            "target": target,
            "job_ids": [job_id],
            "jobs": handlers.parse_scontrol_jobs(str(fixture_stdout)),
            "execution": {
                "status": "fixture",
                "command_preview": quote_linux_args(["scontrol", "show", "job", job_id, "-o"]),
            },
        }
    handlers = get_remote_cluster_handlers()
    return handlers.remote_job_detail(
        {
            "target": target,
            "job_ids": [job_id],
            "timeout_seconds": arguments.get("timeout_seconds") or 120,
        }
    )


def build_gaussian_submit_provenance(
    arguments: JsonDict,
    *,
    logical_task_id: str,
    family: str,
    input_file: str,
    runtime: JsonDict,
    node: str,
    partition: str,
    submitted_at: str,
    job_id: str | None,
) -> JsonDict:
    supersedes_job_ids = [str(job_id) for job_id in arguments.get("supersedes_job_ids") or []]
    recovery_reason = optional_string(arguments.get("recovery_reason"))
    return {
        "engine": "gaussian",
        "scheduler": "slurm",
        "logical_task_id": logical_task_id,
        "task_family": family,
        "input_file": input_file,
        "workdir": str(arguments["workdir"]),
        "node": node,
        "partition": partition,
        "runtime": runtime,
        "job_id": job_id,
        "submitted_at": submitted_at,
        "completed_at": None,
        "scheduler_completed": False,
        "gaussian_normal_termination": None,
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
        "supersedes_job_ids": supersedes_job_ids,
        "recovery_reason": recovery_reason,
        "recovery_proposal_id": optional_string(
            dict(arguments.get("recovery_proposal") or {}).get("proposal_id")
        ),
        "parent_task_id": optional_string(arguments.get("recovery_parent_task_id")),
        "parent_run_id": optional_string(arguments.get("recovery_parent_run_id")),
        "parent_attempt_id": optional_string(arguments.get("recovery_parent_attempt_id")),
        "attempt_id": optional_string(arguments.get("recovery_new_attempt_id")),
    }


def gaussian_recovery_ledger_destination(arguments: JsonDict, *, backend: str) -> JsonDict:
    ledger_path = optional_string(arguments.get("local_or_remote_ledger_path"))
    location = optional_string(arguments.get("ledger_backend"))
    if location is not None and location not in {"local", "remote"}:
        raise ValueError("recovery_ledger_backend_invalid")
    if not ledger_path:
        if location:
            raise ValueError("recovery_ledger_path_required")
        return {"status": "SKIP", "reason": "lineage_ledger_not_requested"}
    windows_path = bool(re.match(r"^[A-Za-z]:[\\/]", ledger_path) or "\\" in ledger_path)
    location = location or ("local" if windows_path else backend)
    if location == "local":
        if windows_path and os.name != "nt":
            raise ValueError("recovery_ledger_windows_path_on_posix")
        project = resolve_project_root()
        candidate = Path(ledger_path).expanduser()
        if not candidate.is_absolute():
            candidate = project / candidate
        if ".." in candidate.parts:
            raise ValueError("recovery_ledger_parent_traversal_forbidden")
        roots = [project]
        if evidence_value := optional_string(os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")):
            evidence = Path(evidence_value)
            if evidence.is_absolute() and ".." not in evidence.parts and evidence.is_dir():
                assert_no_reparse_path(evidence, evidence)
                roots.append(evidence.resolve())
        for root in sorted(roots, key=lambda value: len(value.parts), reverse=True):
            if candidate.is_relative_to(root):
                assert_no_reparse_path(root, candidate)
                resolved = candidate.resolve()
                forbidden = [PROJECT_ROOT, Path(__file__).resolve().parents[2]]
                if install_root := os.environ.get("CHEM_COMPUTE_INSTALL_ROOT"):
                    forbidden.append(Path(install_root).resolve())
                if any(resolved.is_relative_to(item) for item in forbidden):
                    raise ValueError("recovery_ledger_inside_source_or_installation")
                return {
                    "status": "PASS",
                    "backend": location,
                    "ledger_path": str(candidate),
                    "scope_root": str(root),
                }
        raise ValueError("recovery_ledger_outside_project_or_evidence")
    if any(character in ledger_path for character in ("\\", "$", "~", "\n", "\r", "\x00")):
        raise ValueError("recovery_ledger_literal_posix_path_required")
    if blocker := remote_read_path_blocker(ledger_path, remote_root=REMOTE_PROJECT_ROOT):
        raise ValueError(blocker)
    return {"status": "PASS", "backend": location, "ledger_path": ledger_path}


def gaussian_recovery_ledger_remote_operation(
    destination: JsonDict, *, target: str, timeout_seconds: int, entry: JsonDict | None = None
) -> JsonDict:
    result = run_remote_process(
        target=target,
        remote_command="python3 -c "
        + quote_linux(remote_ledger_script())
        + " "
        + quote_linux(json.dumps([destination["ledger_path"], destination["scope_root"], entry])),
        timeout_seconds=min(timeout_seconds, 15),
        expected_outputs=[],
        tool_id="remote-gaussian-recovery-lineage"
        if entry
        else "remote-gaussian-recovery-lineage-preflight",
        side_effect_level="P3_remote_file_write" if entry else "P0_readonly",
    )
    if result.get("status") != "completed":
        return {
            "status": "BLOCK",
            "failure_class": "recovery_ledger_transport_failed",
            "execution": result,
        }
    try:
        payload = json.loads(str(result.get("stdout") or ""))
        expected_status = "ok" if entry else "PASS"
        if not isinstance(payload, dict) or payload.get("status") != expected_status:
            return {"status": "BLOCK", "observation": payload}
        if payload.get("ledger_path") != destination["ledger_path"]:
            raise ValueError("recovery_ledger_response_path_mismatch")
        if entry and any(
            payload.get("entry", {}).get(key) != entry.get(key)
            for key in (
                "replacement_job_id",
                "workdir",
                "supersedes_job_ids",
                "recovery_reason",
                "logical_task_id",
                "recovery_proposal_id",
                "parent_task_id",
                "parent_run_id",
                "parent_attempt_id",
                "attempt_id",
            )
        ):
            raise ValueError("recovery_ledger_response_entry_mismatch")
        return payload
    except (ValueError, TypeError, AttributeError) as exc:
        return {
            "status": "BLOCK",
            "failure_class": "recovery_ledger_protocol_error",
            "error": str(exc),
        }


def gaussian_recovery_ledger_preflight(
    arguments: JsonDict, *, backend: str, target: str, authorization: JsonDict
) -> JsonDict:
    try:
        destination = gaussian_recovery_ledger_destination(arguments, backend=backend)
        if destination["status"] == "SKIP":
            return destination
        if destination["backend"] == "local":
            check = recovery_ledger_operation(destination["ledger_path"], destination["scope_root"])
        else:
            ledger_path = destination["ledger_path"]
            scopes = [str(scope) for scope in authorization.get("path_scopes") or []]
            matching = [scope for scope in scopes if path_in_scope(ledger_path, scope)]
            if authorization.get("status") != "authorized" or not matching:
                raise ValueError("recovery_ledger_outside_authorized_remote_scope")
            scope = max(matching, key=len)
            destination["scope_root"] = (
                scope if remote_path_under(scope, REMOTE_PROJECT_ROOT) else REMOTE_PROJECT_ROOT
            )
            check = gaussian_recovery_ledger_remote_operation(
                destination,
                target=target,
                timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            )
        return {**destination, **check}
    except Exception as exc:
        return {"status": "BLOCK", "failure_class": type(exc).__name__, "error": str(exc)}


def write_gaussian_recovery_lineage(
    arguments: JsonDict,
    *,
    backend: str,
    target: str,
    replacement_job_id: str | None,
    provenance: JsonDict,
    ledger_preflight: JsonDict | None = None,
) -> JsonDict:
    entry = {
        "replacement_job_id": replacement_job_id,
        "supersedes_job_ids": [str(job_id) for job_id in arguments.get("supersedes_job_ids") or []],
        "recovery_reason": optional_string(arguments.get("recovery_reason")),
        "logical_task_id": provenance.get("logical_task_id"),
        "workdir": provenance.get("workdir"),
        "submitted_at": provenance.get("submitted_at"),
        "target": target,
        "recovery_proposal_id": provenance.get("recovery_proposal_id"),
        "parent_task_id": provenance.get("parent_task_id"),
        "parent_run_id": provenance.get("parent_run_id"),
        "parent_attempt_id": provenance.get("parent_attempt_id"),
        "attempt_id": provenance.get("attempt_id"),
    }
    destination = ledger_preflight
    try:
        if destination is None:
            destination = gaussian_recovery_ledger_preflight(
                arguments,
                backend=backend,
                target=target,
                authorization=validate_gaussian_authorization(
                    arguments, action="submit_canonical_slurm"
                ),
            )
        if destination.get("status") == "SKIP":
            return destination
        if destination.get("status") != "PASS":
            raise ValueError("recovery_ledger_preflight_failed")
        if destination["backend"] == "local":
            result = recovery_ledger_operation(
                destination["ledger_path"], destination["scope_root"], entry
            )
        else:
            result = gaussian_recovery_ledger_remote_operation(
                destination,
                target=target,
                timeout_seconds=int(arguments.get("timeout_seconds") or 120),
                entry=entry,
            )
        if result.get("status") == "ok":
            return {**result, "backend": destination["backend"]}
        failure = result
    except Exception as exc:
        failure = {"status": "BLOCK", "failure_class": type(exc).__name__, "error": str(exc)}
    return {
        "status": "failed",
        "failure": failure,
        "backend": (destination or {}).get("backend"),
        "ledger_path": (destination or {}).get("ledger_path"),
        "entry": entry,
        "replacement_job_id": replacement_job_id,
        "retry_submission_allowed": False,
        "next_action": "Preserve the submitted job ID. Repair or append only this ledger entry; do not resubmit the calculation.",
    }


def write_remote_gaussian_provenance_job_id(
    *, target: str, provenance_path: str, job_id: str, timeout_seconds: int
) -> JsonDict:
    script = "\n".join(
        [
            f"path={quote_linux(provenance_path)}",
            f"job_id={quote_linux(job_id)}",
            'python3 - "$path" "$job_id" <<\'PY\'',
            "import json, sys",
            "path, job_id = sys.argv[1], sys.argv[2]",
            "with open(path, encoding='utf-8') as handle:",
            "    payload = json.load(handle)",
            "payload['job_id'] = job_id",
            "with open(path, 'w', encoding='utf-8') as handle:",
            "    json.dump(payload, handle, indent=2)",
            "PY",
        ]
    )
    return run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(script),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="remote-gaussian-provenance-update",
        side_effect_level="P3_remote_file_write",
    )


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


def gaussian_node_resource_catalog(overrides: object) -> dict[str, JsonDict]:
    catalog: dict[str, JsonDict] = {
        "48": {
            "partition": "48cores",
            "cpus_per_task": 48,
            "exclusive": True,
            "memory": "110GB",
            "nprocshared": 48,
        },
        "52": {
            "partition": "52cores",
            "cpus_per_task": 52,
            "exclusive": True,
            "memory": "120GB",
            "nprocshared": 52,
        },
        "64": {
            "partition": "64cores",
            "cpus_per_task": 64,
            "exclusive": True,
            "memory": "160GB",
            "nprocshared": 64,
        },
        "104": {
            "partition": "104cores",
            "cpus_per_task": 104,
            "exclusive": True,
            "memory": "240GB",
            "nprocshared": 64,
        },
    }
    if isinstance(overrides, dict):
        for key, value in overrides.items():
            normalized = str(key).replace("cores", "").strip()
            if isinstance(value, dict):
                base = dict(catalog.get(normalized, {}))
                base.update(value)
                catalog[normalized] = normalize_gaussian_resource_block(base)
    return {key: normalize_gaussian_resource_block(value) for key, value in catalog.items()}


def normalize_gaussian_resource_block(value: JsonDict) -> JsonDict:
    partition = str(value.get("partition") or "")
    cpus = positive_int(
        value.get("cpus_per_task") or value.get("cpus") or value.get("ntasks"), default=1
    )
    nproc = positive_int(value.get("nprocshared") or cpus, default=cpus)
    memory = str(value.get("memory") or value.get("mem") or "")
    return {
        "partition": partition,
        "cpus_per_task": cpus,
        "exclusive": bool(value.get("exclusive", True)),
        "memory": memory,
        "nprocshared": nproc,
    }


def adapt_gaussian_resource_payload(payload: object, resources: JsonDict) -> object:
    if isinstance(payload, dict):
        adapted = {}
        for key, value in payload.items():
            lower = str(key).lower()
            if lower in {"partition", "queue"}:
                adapted[key] = resources["partition"]
            elif lower in {"cpus_per_task", "cpus", "ntasks"}:
                adapted[key] = resources["cpus_per_task"]
            elif lower in {"exclusive"}:
                adapted[key] = resources["exclusive"]
            elif lower in {"memory", "mem"}:
                adapted[key] = resources["memory"]
            elif lower in {"nprocshared", "nproc", "%nprocshared"}:
                adapted[key] = resources["nprocshared"]
            elif lower in {
                "resources",
                "resource",
                "resource_block",
                "scheduler_resources",
            } and isinstance(value, dict):
                nested = dict(adapt_gaussian_resource_payload(value, resources))
                nested.update(resources)
                adapted[key] = nested
            else:
                adapted[key] = adapt_gaussian_resource_payload(value, resources)
        return adapted
    if isinstance(payload, list):
        return [adapt_gaussian_resource_payload(item, resources) for item in payload]
    if isinstance(payload, str):
        return adapt_gaussian_resource_text(payload, resources)
    return payload


def adapt_gaussian_resource_text(text: str, resources: JsonDict) -> str:
    updated = re.sub(r"(?m)^#SBATCH\s+-p\s+\S+", f"#SBATCH -p {resources['partition']}", text)
    updated = re.sub(
        r"(?m)^#SBATCH\s+--partition=\S+",
        f"#SBATCH --partition={resources['partition']}",
        updated,
    )
    updated = re.sub(
        r"(?m)^#SBATCH\s+--cpus-per-task=\d+",
        f"#SBATCH --cpus-per-task={resources['cpus_per_task']}",
        updated,
    )
    updated = re.sub(
        r"(?m)^#SBATCH\s+--mem=\S+",
        f"#SBATCH --mem={resources['memory']}",
        updated,
    )
    updated = re.sub(
        r"(?mi)^%nprocshared=\d+",
        f"%nprocshared={resources['nprocshared']}",
        updated,
    )
    updated = re.sub(r"104cores|64cores|52cores|48cores", str(resources["partition"]), updated)
    return updated


def inject_gaussian_resource_provenance(
    payload: object, *, node_class: str, resources: JsonDict, source_path: Path
) -> object:
    if not isinstance(payload, dict):
        return payload
    adapted = dict(payload)
    provenance = dict(adapted.get("chem_compute_resource_adaptation") or {})
    provenance.update(
        {
            "schema_version": "chem_compute_gaussian_node_resource_adaptation.v1",
            "node_class": node_class,
            "resources": resources,
            "source_path": str(source_path),
            "adapted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "scheduler_completed": False,
            "gaussian_normal_termination": None,
            "scientific_gate_status": "unknown",
            "publication_ready": False,
            "can_promote_to_success": False,
        }
    )
    adapted["chem_compute_resource_adaptation"] = provenance
    return adapted


def path_basename(path: str) -> str:
    normalized = path.rstrip("/\\")
    return re.split(r"[/\\]", normalized)[-1] if normalized else normalized


def positive_int(value: object, *, default: int) -> int:
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def gaussian_scheduler_script(
    *,
    scheduler: str,
    job_name: str,
    module: str,
    input_file: str,
    runtime: JsonDict | None = None,
    partition: str | None = None,
    node: str | None = None,
    executable: str = "g16",
    scratch_root: str = "$HOME/gaussian_scratch",
) -> str:
    if scheduler == "slurm":
        runtime = runtime or {
            "nodes": 1,
            "ntasks": 1,
            "cpus_per_task": 1,
            "walltime": "00:10:00",
            "memory": "",
            "exclusive": False,
            "output": "gaussian.%j.out",
            "error": "gaussian.%j.err",
        }
        return render_gaussian_slurm_script(
            workdir="$SLURM_SUBMIT_DIR",
            input_file=input_file,
            log_file=f"{Path(input_file).stem}.log",
            job_name=job_name,
            partition=partition or str(runtime.get("partition") or "compute"),
            node=node or "",
            runtime=runtime,
            module=module,
            executable=executable,
            scratch_root=scratch_root,
        )
    return "\n".join(
        [
            "#!/usr/bin/env bash",
            f"#PBS -N {job_name}",
            "#PBS -l nodes=1:ppn=1",
            "#PBS -l walltime=00:10:00",
            "set -euo pipefail",
            'cd "$PBS_O_WORKDIR"',
            f"module load {module}",
            f"g16 < {input_file} > {Path(input_file).stem}.log",
            "",
        ]
    )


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


def validate_remote_authorization(arguments: JsonDict, *, action: str) -> JsonDict:
    token = optional_string(arguments.get("authorization_ticket"))
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if token:
        return {
            "status": "missing",
            "mode": "inline_rejected",
            "action": action,
            "blockers": ["authorization_ticket_path_required"],
        }
    if ticket_path:
        remote_workdir = optional_string(arguments.get("remote_workdir"))
        remote_path = optional_string(arguments.get("remote_path"))
        workdir = optional_string(arguments.get("workdir"))
        command_candidates = [action]
        if remote_workdir:
            command_candidates.append(f"{action} remote_workdir={remote_workdir}")
        if remote_path:
            command_candidates.append(f"{action} remote_path={remote_path}")
        if workdir:
            command_candidates.append(f"{action} workdir={workdir}")
        artifact_names = [str(name) for name in arguments.get("artifact_names") or []]
        if action == "collect_vasp_artifacts" and artifact_names:
            command_candidates.append(
                f"{action} remote_workdir={remote_workdir} artifacts={','.join(artifact_names)}"
            )
        if action == "stage_vasp_input_bundle":
            artifact_names = artifact_names or ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
        authorization = validate_authorization_ticket_scope(
            ticket_path=ticket_path,
            command_candidates=command_candidates,
            target=normalize_remote_target(optional_string(arguments.get("target"))),
            remote_paths=[
                path_value
                for path_value in [
                    remote_workdir,
                    remote_path,
                    workdir,
                    optional_string(arguments.get("remote_temp_dir")),
                ]
                if path_value
            ],
            resources=dict(arguments.get("resources") or {}),
            expected_artifacts=artifact_names,
            require_remote_namespace=remote_action_requires_namespace(action),
        )
        return {**authorization, "action": action}
    return {"status": "missing", "action": action}


def remote_action_requires_namespace(action: str) -> bool:
    lowered = action.lower()
    return any(
        marker in lowered
        for marker in (
            "submit",
            "stage",
            "cancel",
            "cleanup",
            "collect",
            "rerun",
            "rehome",
            "materialize",
            "transfer",
            "resume",
        )
    )


def remote_authorization_block(
    arguments: JsonDict, *, action: str, side_effect_level: str
) -> JsonDict | None:
    if not side_effect_level.startswith(("P4", "P5")):
        return None
    authorization = validate_remote_authorization(arguments, action=action)
    if authorization.get("status") == "authorized":
        return None
    blockers = list(authorization.get("blockers") or [])
    if not blockers:
        blockers.append("authorization_ticket_required")
    return {
        "status": "BLOCK",
        "failure_class": "authorization_required",
        "blockers": blockers,
        "authorization": authorization,
        "action": action,
        "side_effect_level": side_effect_level,
        "can_promote_to_success": False,
    }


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


def remote_tail_scheduler_logs(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    log_path = str(arguments["log_path"])
    lines = int(arguments.get("lines") or 80)
    if backend == "local":
        path = Path(log_path).resolve()
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
        return {"status": "ok", "backend": backend, "path": str(path), "lines": content}
    result = remote_tail_file(
        {
            "target": arguments.get("target"),
            "path": log_path,
            "lines": lines,
            "timeout_seconds": arguments.get("timeout_seconds") or 60,
        }
    )
    result["backend"] = backend
    return result


def remote_path_under(path: str, parent: str) -> bool:
    normalized_path = normalize_remote_path_text(path)
    normalized_parent = normalize_remote_path_text(parent)
    return normalized_path == normalized_parent or normalized_path.startswith(
        normalized_parent + "/"
    )


def invalid_remote_artifact_pattern(name: str) -> bool:
    normalized = name.replace("\\", "/")
    return (
        not name
        or "\x00" in name
        or "\n" in name
        or "\r" in name
        or normalized.startswith("/")
        or ".." in normalized.split("/")
    )


def remote_scheduler(arguments: JsonDict) -> JsonDict:
    scheduler_command = str(arguments["scheduler_command"])
    if scheduler_command in ENGINE_SPECIFIC_SCHEDULER_SUBMIT_COMMANDS:
        return engine_specific_submit_required(
            entrypoint="remote_scheduler",
            requested_command=scheduler_command,
        )
    allowed = {
        "squeue",
        "sinfo",
        "sacct",
        "scontrol",
        "scancel",
        "qstat",
        "qdel",
        "pbsnodes",
    }
    if scheduler_command not in allowed:
        raise ValueError(f"unsupported scheduler command: {scheduler_command}")
    if scheduler_command in {"sbatch", "qsub"}:
        return {
            "status": "BLOCK",
            "failure_class": "engine_specific_submit_required",
            "scheduler_command": scheduler_command,
            "blockers": ["engine_specific_submit_required"],
            "recommended_tools": [
                "submit_canonical_vasp_task",
                "remote_submit_canonical_vasp_task",
                "remote_submit_gaussian_slurm",
            ],
            "message": (
                "Generic scheduler submission cannot prove engine input, structure, "
                "parameter, and provenance gates. Use the matching engine safe-submit tool."
            ),
            "remote_scheduler_mutation_executed": False,
            "side_effect_level": "P0_readonly",
        }
    args = [str(arg) for arg in arguments.get("args") or []]
    mutation_commands = {"scancel", "qdel"}
    side_effect_level = (
        "P4_scheduler_mutation" if scheduler_command in mutation_commands else "P3_remote_probe"
    )
    target = normalize_remote_target(optional_string(arguments.get("target")))
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    if scheduler_command in mutation_commands:
        workdir = optional_string(arguments.get("workdir"))
        expected_artifacts = [str(item) for item in arguments.get("expected_outputs") or []]
        resources = dict(arguments.get("resources") or {})
        remote_paths = [workdir] if workdir else []
        candidate = canonical_remote_mutation_command(
            "remote_scheduler",
            scheduler_command=scheduler_command,
            args=args,
            workdir=workdir,
            timeout_seconds=timeout_seconds,
            resources=resources,
            expected_artifacts=expected_artifacts,
        )
        block, _authorization = admit_remote_mutation(
            arguments,
            action=f"remote_scheduler:{scheduler_command}",
            command_candidate=candidate,
            target=target,
            remote_paths=remote_paths,
            timeout_seconds=timeout_seconds,
            expected_artifacts=expected_artifacts,
            side_effect_level=side_effect_level,
        )
        if block:
            return block
    result = run_remote_process(
        target=target,
        remote_command=quote_linux_args([scheduler_command, *args]),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id=scheduler_command,
        side_effect_level=side_effect_level,
    )
    return result


def remote_tail_file(arguments: JsonDict) -> JsonDict:
    if "path" not in arguments:
        if "paths" in arguments:
            return {
                "status": "BLOCK",
                "failure_class": "schema_error",
                "blockers": ["remote_tail_file_requires_path_not_paths"],
                "message": "remote_tail_file requires path, not paths",
            }
        return {
            "status": "BLOCK",
            "failure_class": "schema_error",
            "blockers": ["remote_tail_file_path_required"],
            "message": "remote_tail_file requires path",
        }
    lines = int(arguments.get("lines") or 200)
    path = str(arguments["path"])
    missing_policy = TransportMissingPolicy(
        str(arguments.get("missing_policy") or TransportMissingPolicy.REQUIRED)
    )
    target = normalize_remote_target(optional_string(arguments.get("target")))
    observed_at = datetime.now(UTC)

    def finalize(
        payload: JsonDict,
        observation: TransportPathObservation,
        *,
        limitations: tuple[str, ...] = (),
    ) -> JsonDict:
        client_workdir = str(
            payload.get("client_workdir") or payload.get("workdir") or PROJECT_ROOT
        )
        payload.pop("workdir", None)
        payload["observed_at"] = observed_at.isoformat().replace("+00:00", "Z")
        return project_transport_receipt(
            payload,
            operation=TransportOperation.TAIL_READ,
            execution_location=TransportExecutionLocation.REMOTE_TARGET,
            transport=TransportKind.SSH_COMMAND,
            target=target,
            client_workdir=client_workdir,
            observations=(observation,),
            observed_at=observed_at,
            limitations=limitations,
        )

    if missing_policy == TransportMissingPolicy.NOT_APPLICABLE:
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.NOT_APPLICABLE,
            requested_path=None,
            resolved_path=None,
            missing_policy=TransportMissingPolicy.NOT_APPLICABLE,
            status=TransportPathStatus.NOT_APPLICABLE,
            exists=None,
        )
        return finalize(
            {
                "status": "not_applicable",
                "failure_class": None,
                "path": path,
                "resolved_path": None,
                "exists": None,
                "missing_policy": missing_policy.value,
                "exit_code": None,
                "stdout": "",
                "stderr": "",
                "can_promote_to_success": False,
            },
            observation,
            limitations=("transport_not_invoked_missing_policy_not_applicable",),
        )

    blocker = remote_read_path_blocker(path)
    if not blocker and is_remote_sensitive_content_name(path):
        blocker = "remote_sensitive_content_forbidden"
    if blocker:
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=path,
            resolved_path=None,
            missing_policy=missing_policy,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class=blocker,
                message="remote path was rejected before transport",
                retryable=False,
            ),
        )
        return finalize(
            {
                "status": "BLOCK",
                "failure_class": "remote_read_policy",
                "blockers": [blocker],
                "path": path,
                "resolved_path": None,
                "exists": None,
                "missing_policy": missing_policy.value,
                "stdout": "",
                "stderr": "",
                "can_promote_to_success": False,
            },
            observation,
            limitations=("transport_not_invoked_local_policy_block",),
        )
    result = run_remote_process(
        target=target,
        remote_command=build_guarded_remote_tail_command(path=path, lines=lines),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="tail",
        side_effect_level="P3_remote_read",
        observed_at=observed_at,
    )
    marker, cleaned_stderr = extract_remote_path_probe_marker(str(result.get("stderr") or ""))
    payload = {
        **result,
        "path": path,
        "resolved_path": None,
        "exists": None,
        "missing_policy": missing_policy.value,
        "stderr": cleaned_stderr,
        "can_promote_to_success": False,
    }
    if marker is None:
        failure_class = str(result.get("failure_class") or "remote_path_probe_protocol_error")
        if str(result.get("status") or "").lower() in {"completed", "ok"}:
            payload["status"] = "failed"
            payload["failure_class"] = failure_class
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=path,
            resolved_path=None,
            missing_policy=missing_policy,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class=failure_class,
                message="remote tail transport did not return a valid path observation",
                retryable=failure_class in {"launch_error", "timeout"},
            ),
        )
    elif marker.status == TransportPathStatus.OBSERVED:
        payload["resolved_path"] = marker.resolved_path
        payload["exists"] = True
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=path,
            resolved_path=marker.resolved_path,
            missing_policy=missing_policy,
            status=TransportPathStatus.OBSERVED,
            exists=True,
        )
    elif marker.status == TransportPathStatus.MISSING:
        payload["exists"] = False
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=path,
            resolved_path=None,
            missing_policy=missing_policy,
            status=TransportPathStatus.MISSING,
            exists=False,
        )
        if missing_policy == TransportMissingPolicy.REQUIRED:
            payload["status"] = "BLOCK"
            payload["failure_class"] = "remote_required_file_missing"
            payload["blockers"] = ["remote_required_file_missing"]
        else:
            payload["status"] = "completed"
            payload["failure_class"] = None
            payload.pop("blockers", None)
    else:
        failure_class = marker.failure_class or "remote_path_probe_protocol_error"
        observation = TransportPathObservation(
            logical_name="remote_tail_file",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=path,
            resolved_path=None,
            missing_policy=missing_policy,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class=failure_class,
                message="remote path observation failed before content was read",
                retryable=False,
            ),
        )
        if failure_class == "remote_path_root_escape":
            payload["status"] = "BLOCK"
            payload["failure_class"] = "remote_read_policy"
            payload["blockers"] = [failure_class]
        else:
            payload["status"] = "failed"
            payload["failure_class"] = failure_class
            payload.pop("blockers", None)
    return finalize(payload, observation)


def remote_transfer_profile() -> JsonDict:
    registry = local_tool_registry()
    transfer_tools = {
        tool_id: entry
        for tool_id, entry in registry.items()
        if tool_id in {"ssh", "scp", "sftp", "rsync", "rclone"}
        or str(entry.get("source")) == "chem-tools-bin"
    }
    return {
        "status": "ok",
        "default_target": REMOTE_DEFAULT_TARGET,
        "transfer_tools": transfer_tools,
        "boundary": "transfer commands move files only; artifact promotion still belongs to Chem Compute evidence/artifact contracts",
    }


def remote_policy_block(*, failure_class: str, blocker: str, **details: object) -> JsonDict:
    return {
        "status": "BLOCK",
        "failure_class": failure_class,
        "blockers": [blocker],
        **details,
        "can_promote_to_success": False,
    }


@dataclass(frozen=True, slots=True)
class _RemoteTransferPutReceipt:
    target: str
    local_path: str
    requested_remote_path: str
    resolved_remote_path: str
    method: str
    timeout_seconds: int
    expected_artifacts: tuple[str, ...]
    authorization: JsonDict


@dataclass(frozen=True, slots=True)
class _AuthorizedStageTransfer:
    resolved_workdir: str
    transfer: _RemoteTransferPutReceipt
    authorization: JsonDict


def _execute_remote_transfer_put(receipt: _RemoteTransferPutReceipt) -> JsonDict:
    stdin_text: str | None = None
    if receipt.method == "scp":
        command = [
            local_command_path("scp"),
            "-r",
            receipt.local_path,
            f"{receipt.target}:{receipt.resolved_remote_path}",
        ]
    elif receipt.method == "sftp":
        command = [local_command_path("sftp"), "-b", "-", receipt.target]
        stdin_text = (
            f"put -r {sftp_batch_path(receipt.local_path)} "
            f"{sftp_batch_path(receipt.resolved_remote_path)}\n"
        )
    elif receipt.method == "rsync":
        command = [
            local_command_path("rsync"),
            "-avz",
            *rsync_remote_shell_args(receipt.target),
            msys_path_if_windows(receipt.local_path),
            f"{rsync_remote_target(receipt.target)}:{receipt.resolved_remote_path}",
        ]
    elif receipt.method == "rclone":
        command = [
            local_command_path("rclone"),
            "copy",
            receipt.local_path,
            f"{receipt.target}:{receipt.resolved_remote_path}",
        ]
    else:
        raise ValueError(f"unsupported transfer put method: {receipt.method}")
    result = run_process(
        command=command,
        workdir=str(PROJECT_ROOT),
        timeout_seconds=receipt.timeout_seconds,
        expected_outputs=[],
        tool_id=receipt.method,
        env_id="remote-transfer",
        side_effect_level="P4_remote_file_write",
        stdin_text=stdin_text,
        qualification_boundary=(
            "remote transfer result only; not artifact promotion or final scientific success"
        ),
    )
    return {
        **result,
        "requested_remote_path": receipt.requested_remote_path,
        "resolved_remote_path": receipt.resolved_remote_path,
        "remote_destination_guard": "PASS",
        "expected_remote_artifacts": list(receipt.expected_artifacts),
        "authorization": receipt.authorization,
    }


def remote_transfer_reference_path(value: str, *, target: str) -> tuple[str | None, str | None]:
    text = value.strip()
    if re.match(r"^[A-Za-z]:[\\/]", text) or ":" not in text:
        return None, None
    remote_name, remote_path = text.split(":", 1)
    if normalize_remote_target(remote_name) != target:
        return None, "remote_transfer_target_mismatch"
    if not remote_path.startswith("/"):
        return None, "remote_path_outside_configured_root"
    return remote_path, remote_read_path_blocker(remote_path)


def remote_transfer_reference_paths(
    values: list[str], *, target: str
) -> tuple[list[str], str | None]:
    paths: list[str] = []
    for value in values:
        path, blocker = remote_transfer_reference_path(value, target=target)
        if blocker:
            return [], blocker
        if path:
            paths.append(path)
    return paths, None


def sftp_batch_remote_paths(batch_lines: list[str]) -> tuple[list[str], str | None]:
    remote_paths: list[str] = []
    no_path_commands = {"bye", "exit", "help", "lpwd", "progress", "pwd", "quit", "version", "?"}
    last_path_commands = {
        "cd",
        "chgrp",
        "chmod",
        "chown",
        "df",
        "ls",
        "lstat",
        "mkdir",
        "rm",
        "rmdir",
        "stat",
    }
    for raw_line in batch_lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            tokens = shlex.split(line, posix=True)
        except ValueError:
            return [], "sftp_batch_command_forbidden"
        if not tokens:
            continue
        command = tokens[0].lstrip("-").lower()
        if command.startswith("!"):
            return [], "sftp_batch_command_forbidden"
        args = [token for token in tokens[1:] if not token.startswith("-")]
        paths: list[str]
        if command in no_path_commands:
            paths = []
        elif command in last_path_commands:
            if not args:
                return [], "sftp_batch_command_forbidden"
            paths = [args[-1]]
        elif command in {"get", "reget"}:
            if not args:
                return [], "sftp_batch_command_forbidden"
            paths = [args[0]]
            if is_remote_sensitive_content_name(args[0]):
                return [], "remote_sensitive_content_forbidden"
            return [], "generic_remote_read_requires_remote_transfer_get"
        elif command in {"put", "reput"}:
            if len(args) < 2:
                return [], "sftp_batch_remote_destination_required"
            paths = [args[-1]]
        elif command in {"ln", "rename", "symlink"}:
            if len(args) != 2:
                return [], "sftp_batch_command_forbidden"
            paths = args
        else:
            return [], "sftp_batch_command_forbidden"
        for path in paths:
            blocker = remote_read_path_blocker(path)
            if blocker:
                return [], blocker
            remote_paths.append(path)
    if not remote_paths:
        return [], "sftp_batch_remote_path_required"
    return remote_paths, None


def build_guarded_remote_transfer_destination_command(
    remote_path: str, *, remote_root: str = REMOTE_PROJECT_ROOT
) -> str:
    script = "\n".join(
        [
            "set -eu",
            'transfer_write_block() { printf \'remote_transfer_write_block|%s\\n\' "$1" >&2; exit "$2"; }',
            'resolved_root=$(readlink -f -- "$1") || transfer_write_block root_unresolved 64',
            'resolved_destination=$(readlink -m -- "$2") || transfer_write_block destination_unresolved 65',
            'case "$resolved_destination" in',
            '  "$resolved_root"|"$resolved_root"/*) ;;',
            "  *) transfer_write_block destination_outside_configured_root 66 ;;",
            "esac",
            'printf "%s\\n" "$resolved_destination"',
        ]
    )
    return "bash -lc " + quote_linux(script) + " -- " + quote_linux_args([remote_root, remote_path])


def resolve_remote_transfer_destination(
    target: str | None, path: str, *, timeout_seconds: int = 120
) -> JsonDict:
    result = run_remote_process(
        target=target,
        remote_command=build_guarded_remote_transfer_destination_command(path),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="remote-transfer-destination-guard",
        side_effect_level="P0_readonly",
    )
    lines = [line.strip() for line in str(result.get("stdout") or "").splitlines() if line.strip()]
    return {**result, "path": lines[-1] if lines else None}


def _prepare_authorized_stage_transfer(
    arguments: JsonDict,
    *,
    local_path: Path,
    archive_name: str,
    authorization: JsonDict,
) -> tuple[JsonDict | None, _AuthorizedStageTransfer | None]:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    requested_workdir = str(arguments["remote_workdir"])
    workdir_result = resolve_remote_transfer_destination(
        target,
        requested_workdir,
        timeout_seconds=timeout_seconds,
    )
    if workdir_result.get("status") != "completed" or not workdir_result.get("path"):
        return (
            remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_destination_resolution_failed",
                requested_remote_path=requested_workdir,
                resolve_result=workdir_result,
            ),
            None,
        )
    resolved_workdir = str(workdir_result["path"])
    requested_remote_path = posixpath.join(resolved_workdir, archive_name)
    archive_result = resolve_remote_transfer_destination(
        target,
        requested_remote_path,
        timeout_seconds=timeout_seconds,
    )
    if archive_result.get("status") != "completed" or not archive_result.get("path"):
        return (
            remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_destination_resolution_failed",
                requested_remote_path=requested_remote_path,
                resolve_result=archive_result,
            ),
            None,
        )
    resolved_remote_path = str(archive_result["path"])
    if not remote_path_under(resolved_remote_path, resolved_workdir):
        return (
            remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_destination_outside_authorized_workdir",
                resolved_workdir=resolved_workdir,
                resolved_remote_path=resolved_remote_path,
            ),
            None,
        )
    path_scopes = [str(scope) for scope in authorization.get("path_scopes") or []]
    resolved_paths = [resolved_workdir, resolved_remote_path]
    if authorization.get("status") != "authorized" or any(
        not any(path_in_scope(path, scope) for scope in path_scopes) for path in resolved_paths
    ):
        blockers = list(authorization.get("blockers") or [])
        if "authorization_remote_path_out_of_scope" not in blockers:
            blockers.append("authorization_remote_path_out_of_scope")
        denied_authorization = {
            **authorization,
            "status": "denied",
            "resolved_paths": resolved_paths,
            "blockers": blockers,
        }
        return (
            {
                "status": "BLOCK",
                "failure_class": "authorization_required",
                "blockers": blockers,
                "authorization": denied_authorization,
                "side_effect_level": "P4_remote_file_write",
                "can_promote_to_success": False,
            },
            None,
        )
    resolved_authorization = {
        **authorization,
        "resolved_paths": resolved_paths,
        "resolved_scope_validation": "authorized",
    }
    receipt = _RemoteTransferPutReceipt(
        target=target,
        local_path=str(local_path.resolve()),
        requested_remote_path=requested_remote_path,
        resolved_remote_path=resolved_remote_path,
        method="scp",
        timeout_seconds=timeout_seconds,
        expected_artifacts=(Path(archive_name).name,),
        authorization=resolved_authorization,
    )
    return (
        None,
        _AuthorizedStageTransfer(
            resolved_workdir=resolved_workdir,
            transfer=receipt,
            authorization=resolved_authorization,
        ),
    )


def build_guarded_remote_transfer_source_command(
    remote_path: str,
    *,
    remote_root: str = REMOTE_PROJECT_ROOT,
    scan_descendants: bool = True,
    max_file_bytes: int | None = None,
) -> str:
    if max_file_bytes is not None and (
        type(max_file_bytes) is not int or not 1 <= max_file_bytes <= 128_000_000
    ):
        raise ValueError("remote_file_size_limit_invalid")
    descendant_checks = (
        [
            'if [ -d "$resolved_source" ]; then',
            '  symlink_descendant=$(find "$resolved_source" -mindepth 1 -type l -print -quit)',
            '  [ -z "$symlink_descendant" ] || transfer_read_block remote_source_symlink_forbidden 69',
            '  sensitive_descendant=$(find "$resolved_source" -mindepth 1 \\( -iname POTCAR -o -iname WAVECAR -o -iname CHGCAR -o -iname LOCPOT -o -iname "AECCAR*" \\) -print -quit)',
            '  [ -z "$sensitive_descendant" ] || transfer_read_block remote_sensitive_content_forbidden 70',
            "fi",
        ]
        if scan_descendants
        else []
    )
    script = "\n".join(
        [
            "set -eu",
            'transfer_read_block() { printf \'remote_transfer_read_block|%s\\n\' "$1" >&2; exit "$2"; }',
            'resolved_root=$(readlink -f -- "$1") || transfer_read_block root_unresolved 64',
            '[ ! -L "$2" ] || transfer_read_block remote_source_symlink_forbidden 65',
            'resolved_source=$(readlink -f -- "$2") || transfer_read_block source_unresolved 65',
            'case "$resolved_source" in',
            '  "$resolved_root"|"$resolved_root"/*) ;;',
            "  *) transfer_read_block source_outside_configured_root 66 ;;",
            "esac",
            '[ -f "$resolved_source" ] || [ -d "$resolved_source" ] || transfer_read_block source_type_forbidden 67',
            "source_name=${resolved_source##*/}",
            'source_name_upper=$(printf "%s" "$source_name" | tr "[:lower:]" "[:upper:]")',
            'case "$source_name_upper" in POTCAR|WAVECAR|CHGCAR|LOCPOT|AECCAR*) transfer_read_block remote_sensitive_content_forbidden 68 ;; esac',
            *descendant_checks,
            *(
                [
                    '[ -f "$resolved_source" ] || transfer_read_block remote_file_required 71',
                    'source_size=$(stat -c %s -- "$resolved_source" 2>/dev/null || stat -f %z -- "$resolved_source") || transfer_read_block remote_file_size_unknown 71',
                    f'[ "$source_size" -le {max_file_bytes} ] || transfer_read_block remote_file_too_large 71',
                ]
                if max_file_bytes is not None
                else []
            ),
            'printf "%s\\n" "$resolved_source"',
        ]
    )
    return "bash -lc " + quote_linux(script) + " -- " + quote_linux_args([remote_root, remote_path])


def resolve_remote_transfer_source(
    target: str | None,
    path: str,
    *,
    timeout_seconds: int = 120,
    scan_descendants: bool = True,
    max_file_bytes: int | None = None,
    remote_root: str | None = None,
) -> JsonDict:
    # Prefer the caller's project root; fall back to the global configuration.
    effective_root = (remote_root or "").strip() or REMOTE_PROJECT_ROOT
    result = run_remote_process(
        target=target,
        remote_command=build_guarded_remote_transfer_source_command(
            path,
            remote_root=effective_root,
            scan_descendants=scan_descendants,
            max_file_bytes=max_file_bytes,
        ),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="remote-transfer-source-guard",
        side_effect_level="P0_readonly",
    )
    lines = [line.strip() for line in str(result.get("stdout") or "").splitlines() if line.strip()]
    return {**result, "path": lines[-1] if lines else None}


def _copy_new_download_file(source: str, destination: str) -> str:
    """Publish without replacing a file created while the transfer was in flight."""
    with open(source, "rb") as reader, open(destination, "xb") as writer:
        shutil.copyfileobj(reader, writer)
    return destination


def remote_transfer_get(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    requested_remote_path = str(arguments["remote_path"])
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    # Prefer the caller's project root; fall back to the global configuration.
    transfer_root = optional_string(arguments.get("remote_root")) or REMOTE_PROJECT_ROOT
    blocker = remote_read_path_blocker(requested_remote_path, remote_root=transfer_root)
    if not blocker and is_remote_sensitive_content_name(requested_remote_path):
        blocker = "remote_sensitive_content_forbidden"
    if blocker:
        return {
            "status": "BLOCK",
            "failure_class": "remote_read_policy",
            "blockers": [blocker],
            "requested_remote_path": requested_remote_path,
            "can_promote_to_success": False,
        }
    allowed_root_value = optional_string(arguments.get("allowed_local_root"))
    if not allowed_root_value:
        return {
            "status": "BLOCK",
            "failure_class": "local_write_policy",
            "blockers": ["allowed_local_root_required"],
            "can_promote_to_success": False,
        }
    try:
        allowed_local_root = Path(allowed_root_value).expanduser().resolve(strict=True)
    except OSError:
        return {
            "status": "BLOCK",
            "failure_class": "local_write_policy",
            "blockers": ["allowed_local_root_invalid"],
            "allowed_local_root": allowed_root_value,
            "can_promote_to_success": False,
        }
    if not allowed_local_root.is_dir():
        return {
            "status": "BLOCK",
            "failure_class": "local_write_policy",
            "blockers": ["allowed_local_root_invalid"],
            "allowed_local_root": str(allowed_local_root),
            "can_promote_to_success": False,
        }
    requested_local_path = Path(str(arguments["local_path"])).expanduser()
    if not requested_local_path.is_absolute():
        requested_local_path = allowed_local_root / requested_local_path
    if requested_local_path.exists() or requested_local_path.is_symlink():
        return {
            "status": "BLOCK",
            "failure_class": "local_write_policy",
            "blockers": ["local_destination_exists"],
            "can_promote_to_success": False,
        }
    local_path_object = requested_local_path.resolve(strict=False)
    local_parent = local_path_object.parent.resolve(strict=False)
    try:
        local_path_object.relative_to(allowed_local_root)
        local_parent.relative_to(allowed_local_root)
    except ValueError:
        return {
            "status": "BLOCK",
            "failure_class": "local_write_policy",
            "blockers": ["local_destination_outside_allowed_root"],
            "local_path": str(local_path_object),
            "allowed_local_root": str(allowed_local_root),
            "can_promote_to_success": False,
        }
    resolve_result = resolve_remote_transfer_source(
        target,
        requested_remote_path,
        timeout_seconds=timeout_seconds,
        remote_root=transfer_root,
        **({"max_file_bytes": arguments["max_bytes"]} if "max_bytes" in arguments else {}),
    )
    if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
        return {
            "status": "BLOCK",
            "failure_class": "remote_read_policy",
            "blockers": ["remote_source_resolution_failed"],
            "requested_remote_path": requested_remote_path,
            "resolve_result": resolve_result,
            "can_promote_to_success": False,
        }
    remote_path = str(resolve_result["path"])
    blocker = remote_read_path_blocker(remote_path, remote_root=transfer_root)
    if not blocker and is_remote_sensitive_content_name(remote_path):
        blocker = "remote_sensitive_content_forbidden"
    if blocker:
        return {
            "status": "BLOCK",
            "failure_class": "remote_read_policy",
            "blockers": [blocker],
            "requested_remote_path": requested_remote_path,
            "resolved_remote_path": remote_path,
            "can_promote_to_success": False,
        }
    final_path = str(local_path_object)
    method = str(arguments.get("method") or "scp").lower()
    if method not in {"scp", "sftp", "rsync", "rclone"}:
        raise ValueError(f"unsupported transfer get method: {method}")
    if bool(arguments.get("create_parents")):
        local_parent.mkdir(parents=True, exist_ok=True)
    staging_root = Path(tempfile.mkdtemp(prefix=".chem-download-", dir=local_parent))
    staged_path = staging_root / local_path_object.name
    local_path = str(staged_path)
    stdin_text: str | None = None
    if method == "scp":
        command = [local_command_path("scp"), "-r", f"{target}:{remote_path}", local_path]
    elif method == "sftp":
        command = [local_command_path("sftp"), "-b", "-", target]
        stdin_text = f"get -r {sftp_batch_path(remote_path)} {sftp_batch_path(local_path)}\n"
    elif method == "rsync":
        command = [
            local_command_path("rsync"),
            "-avz",
            *rsync_remote_shell_args(target),
            f"{rsync_remote_target(target)}:{remote_path}",
            msys_path_if_windows(local_path),
        ]
    elif method == "rclone":
        command = [local_command_path("rclone"), "copy", f"{target}:{remote_path}", local_path]
    else:
        raise ValueError(f"unsupported transfer get method: {method}")
    result = run_process(
        command=command,
        workdir=str(PROJECT_ROOT),
        timeout_seconds=timeout_seconds,
        expected_outputs=[
            local_path,
            *[str(path) for path in arguments.get("expected_outputs") or []],
        ],
        tool_id=method,
        env_id="remote-transfer",
        side_effect_level="P3_transfer_or_remote",
        stdin_text=stdin_text,
        qualification_boundary="remote transfer result only; not artifact promotion or final scientific success",
    )
    if result.get("status") == "completed":
        try:
            if staged_path.is_symlink() or (
                staged_path.is_dir() and any(item.is_symlink() for item in staged_path.rglob("*"))
            ):
                raise ValueError("download_symlink_forbidden")
            if "max_bytes" in arguments and (
                not staged_path.is_file() or staged_path.stat().st_size > arguments["max_bytes"]
            ):
                raise ValueError("download_file_too_large")
            if local_path_object.parent.resolve() != local_parent:
                raise ValueError("local_destination_parent_changed")
            if staged_path.is_dir():
                shutil.copytree(
                    staged_path, local_path_object, copy_function=_copy_new_download_file
                )
            else:
                _copy_new_download_file(str(staged_path), final_path)
        except (OSError, ValueError) as exc:
            return {
                **result,
                "status": "BLOCK",
                "blockers": [
                    "local_destination_exists"
                    if isinstance(exc, FileExistsError)
                    else "download_publish_failed"
                ],
                "local_path": final_path,
                "staging_path": str(staging_root),
                "publication_error": type(exc).__name__,
                "can_promote_to_success": False,
            }
        shutil.rmtree(staging_root)
        result["artifacts"] = [
            {
                "path": final_path,
                "exists": True,
                "size": local_path_object.stat().st_size if local_path_object.is_file() else None,
            }
        ]
    return {
        **result,
        "requested_remote_path": requested_remote_path,
        "resolved_remote_path": remote_path,
        "local_path": final_path,
        "staging_path": str(staging_root) if result.get("status") != "completed" else None,
        "allowed_local_root": str(allowed_local_root),
        "remote_source_guard": "PASS",
        "local_destination_guard": "PASS",
    }


def remote_transfer_put(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    requested_local_path = Path(str(arguments["local_path"])).expanduser()
    if not requested_local_path.is_absolute():
        requested_local_path = PROJECT_ROOT / requested_local_path
    local_path = str(requested_local_path.resolve())
    requested_remote_path = str(arguments["remote_path"])
    method = str(arguments.get("method") or "scp").lower()
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    expected_artifacts = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    path_blocker = remote_read_path_blocker(requested_remote_path)
    if path_blocker:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=path_blocker,
            requested_remote_path=requested_remote_path,
        )
    candidate = canonical_remote_mutation_command(
        "remote_transfer_put",
        target=target,
        method=method,
        local_path=local_path,
        remote_path=requested_remote_path,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_transfer_put",
        command_candidate=candidate,
        target=target,
        remote_paths=[requested_remote_path],
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return block
    resolve_result = resolve_remote_transfer_destination(
        target,
        requested_remote_path,
        timeout_seconds=timeout_seconds,
    )
    if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker="remote_destination_resolution_failed",
            requested_remote_path=requested_remote_path,
            resolve_result=resolve_result,
        )
    remote_path = str(resolve_result["path"])
    path_blocker = remote_read_path_blocker(remote_path)
    if path_blocker:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=path_blocker,
            requested_remote_path=requested_remote_path,
            resolved_remote_path=remote_path,
        )
    resolved_block, _resolved_authorization = admit_remote_mutation(
        arguments,
        action="remote_transfer_put",
        command_candidate=candidate,
        target=target,
        remote_paths=[remote_path],
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if resolved_block:
        return resolved_block
    return _execute_remote_transfer_put(
        _RemoteTransferPutReceipt(
            target=target,
            local_path=local_path,
            requested_remote_path=requested_remote_path,
            resolved_remote_path=remote_path,
            method=method,
            timeout_seconds=timeout_seconds,
            expected_artifacts=tuple(expected_artifacts),
            authorization=_resolved_authorization,
        )
    )


def remote_rsync(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    args = [str(arg) for arg in arguments.get("args") or ["-avz"]]
    raw_workdir = optional_string(arguments.get("workdir"))
    workdir = str(Path(raw_workdir).expanduser().resolve()) if raw_workdir else None
    raw_source = str(arguments["source"])
    raw_destination = str(arguments["destination"])
    remote_paths, path_blocker = remote_transfer_reference_paths(
        [raw_source, raw_destination], target=target
    )
    if path_blocker:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=path_blocker,
            source=raw_source,
            destination=raw_destination,
        )
    remote_source_path, _source_blocker = remote_transfer_reference_path(raw_source, target=target)
    if remote_source_path and is_remote_sensitive_content_name(remote_source_path):
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="remote_sensitive_content_forbidden",
            remote_source_path=remote_source_path,
        )
    if remote_source_path:
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="generic_remote_read_requires_remote_transfer_get",
            remote_source_path=remote_source_path,
        )

    def canonical_local_or_remote(value: str) -> str:
        remote_path, _blocker = remote_transfer_reference_path(value, target=target)
        if remote_path:
            return value
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = Path(workdir or PROJECT_ROOT) / path
        return str(path.resolve())

    source = canonical_local_or_remote(raw_source)
    destination = canonical_local_or_remote(raw_destination)
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    expected_artifacts = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    candidate = canonical_remote_mutation_command(
        "remote_rsync",
        target=target,
        source=source,
        destination=destination,
        args=args,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_rsync",
        command_candidate=candidate,
        target=target,
        remote_paths=remote_paths,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return block
    command = [
        local_command_path("rsync"),
        *args,
        msys_path_if_windows(source),
        msys_path_if_windows(destination),
    ]
    return run_process(
        command=command,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_artifacts,
        tool_id="rsync",
        env_id="remote-transfer",
        side_effect_level="P4_remote_file_write",
        qualification_boundary="rsync transfer result only; not artifact promotion or final scientific success",
    )


def remote_sftp_batch(arguments: JsonDict) -> JsonDict:
    batch_lines = [str(line) for line in arguments["batch_lines"]]
    if not batch_lines:
        raise ValueError("batch_lines must not be empty")
    if any("\n" in line or "\r" in line for line in batch_lines):
        raise ValueError("sftp batch lines must not contain embedded newlines")
    target = normalize_remote_target(optional_string(arguments.get("target")))
    remote_paths, path_blocker = sftp_batch_remote_paths(batch_lines)
    if path_blocker:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=path_blocker,
            batch_lines=batch_lines,
        )
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    expected_artifacts = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    candidate = canonical_remote_mutation_command(
        "remote_sftp_batch",
        target=target,
        batch_lines=batch_lines,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_sftp_batch",
        command_candidate=candidate,
        target=target,
        remote_paths=remote_paths,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return block
    return run_process(
        command=[local_command_path("sftp"), "-b", "-", target],
        workdir=str(PROJECT_ROOT),
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_artifacts,
        tool_id="sftp",
        env_id="remote-transfer",
        side_effect_level="P4_remote_file_write",
        stdin_text="\n".join(batch_lines) + "\n",
        qualification_boundary="sftp batch result only; not artifact promotion or final scientific success",
    )


def remote_rclone(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    subcommand = str(arguments["subcommand"]).lower()
    one_path_commands = {"ls", "lsd", "lsf", "size", "mkdir"}
    two_path_commands = {"copy", "copyto", "sync", "move", "moveto", "check"}
    allowed = one_path_commands | two_path_commands
    if subcommand not in allowed:
        raise ValueError(f"unsupported rclone subcommand: {subcommand}")
    args = [str(arg) for arg in arguments.get("args") or []]
    raw_source = optional_string(arguments.get("source"))
    raw_destination = optional_string(arguments.get("destination"))
    raw_workdir = optional_string(arguments.get("workdir"))
    workdir = str(Path(raw_workdir).expanduser().resolve()) if raw_workdir else None

    def canonical_local_or_remote(value: str | None) -> str | None:
        if value is None:
            return None
        remote_path, _blocker = remote_transfer_reference_path(value, target=target)
        if remote_path:
            return value
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = Path(workdir or PROJECT_ROOT) / path
        return str(path.resolve())

    source = canonical_local_or_remote(raw_source)
    destination = canonical_local_or_remote(raw_destination)
    if subcommand in one_path_commands:
        if not source:
            raise ValueError(f"rclone {subcommand} requires source")
    else:
        if not source or not destination:
            raise ValueError(f"rclone {subcommand} requires source and destination")
    remote_paths, path_blocker = remote_transfer_reference_paths(
        [value for value in [raw_source, raw_destination] if value],
        target=target,
    )
    if path_blocker:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker=path_blocker,
            source=raw_source,
            destination=raw_destination,
        )
    if raw_source:
        remote_source_path, _source_blocker = remote_transfer_reference_path(
            raw_source, target=target
        )
        if remote_source_path and is_remote_sensitive_content_name(remote_source_path):
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_sensitive_content_forbidden",
                remote_source_path=remote_source_path,
            )
        if remote_source_path:
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="generic_remote_read_requires_remote_transfer_get",
                remote_source_path=remote_source_path,
            )
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    expected_artifacts = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    candidate = canonical_remote_mutation_command(
        "remote_rclone",
        target=target,
        subcommand=subcommand,
        source=source,
        destination=destination,
        args=args,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_rclone",
        command_candidate=candidate,
        target=target,
        remote_paths=remote_paths,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return block
    if subcommand in one_path_commands:
        command = [local_command_path("rclone"), subcommand, str(source), *args]
    else:
        command = [local_command_path("rclone"), subcommand, source, destination, *args]
    return run_process(
        command=command,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_artifacts,
        tool_id="rclone",
        env_id="remote-transfer",
        side_effect_level="P4_remote_file_write",
        qualification_boundary="rclone result only; not artifact promotion or final scientific success",
    )


def sftp_batch_path(path: str) -> str:
    if "\n" in path or "\r" in path:
        raise ValueError("sftp paths must not contain embedded newlines")
    return shlex.quote(path.replace("\\", "/"))


def msys_path_if_windows(path: str) -> str:
    if re.match(r"^[^\\/:\s]+:", path) and not re.match(r"^[A-Za-z]:[\\/]", path):
        return path
    match = re.match(r"^([A-Za-z]):[\\/](.*)$", path)
    if not match:
        return path
    drive = match.group(1).lower()
    tail = match.group(2).replace("\\", "/")
    return f"/{drive}/{tail}"


def ssh_config_for_target(target: str) -> dict[str, str]:
    completed = subprocess.run(
        [local_command_path("ssh"), "-G", target],
        cwd=str(PROJECT_ROOT),
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )
    if completed.returncode != 0:
        return {}
    config: dict[str, str] = {}
    for line in completed.stdout.splitlines():
        if " " not in line:
            continue
        key, value = line.split(" ", 1)
        key = key.strip().lower()
        value = value.strip()
        if key in {"hostname", "user", "port", "identityfile"} and value:
            config[key] = value
    return config


def rsync_remote_target(target: str) -> str:
    config = ssh_config_for_target(target)
    hostname = config.get("hostname")
    user = config.get("user")
    if not hostname or hostname == target:
        return target
    return f"{user}@{hostname}" if user else hostname


def rsync_remote_shell_args(target: str) -> list[str]:
    config = ssh_config_for_target(target)
    if not config:
        return []
    ssh_parts = ["ssh"]
    if port := config.get("port"):
        ssh_parts.extend(["-p", port])
    if identity := config.get("identityfile"):
        ssh_parts.extend(["-i", msys_path_if_windows(identity)])
    known_hosts = Path.home() / ".ssh" / "known_hosts"
    if known_hosts.exists():
        ssh_parts.extend(["-o", f"UserKnownHostsFile={msys_path_if_windows(str(known_hosts))}"])
    return ["-e", " ".join(shlex.quote(part) for part in ssh_parts)]


def remote_checksum(arguments: JsonDict) -> JsonDict:
    location = str(arguments["location"]).lower()
    requested_path = str(arguments["path"])
    algorithm = str(arguments.get("algorithm") or "sha256").lower()
    if algorithm not in {"sha256", "md5"}:
        raise ValueError(f"unsupported checksum algorithm: {algorithm}")
    if location == "local":
        return local_checksum(path=Path(requested_path), algorithm=algorithm)
    if location == "remote":
        checksum_root = optional_string(arguments.get("remote_root")) or REMOTE_PROJECT_ROOT
        blocker = remote_read_path_blocker(requested_path, remote_root=checksum_root)
        if not blocker and is_remote_sensitive_content_name(requested_path):
            blocker = "remote_sensitive_content_forbidden"
        if blocker:
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker=blocker,
                requested_remote_path=requested_path,
            )
        target = normalize_remote_target(optional_string(arguments.get("target")))
        timeout_seconds = int(arguments.get("timeout_seconds") or 120)
        resolve_result = resolve_remote_transfer_source(
            target,
            requested_path,
            timeout_seconds=timeout_seconds,
            remote_root=checksum_root,
        )
        if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_source_resolution_failed",
                requested_remote_path=requested_path,
                resolve_result=resolve_result,
            )
        path = str(resolve_result["path"])
        blocker = remote_read_path_blocker(path, remote_root=checksum_root)
        if not blocker and is_remote_sensitive_content_name(path):
            blocker = "remote_sensitive_content_forbidden"
        if blocker:
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker=blocker,
                requested_remote_path=requested_path,
                resolved_remote_path=path,
            )
        command = "sha256sum" if algorithm == "sha256" else "md5sum"
        result = run_remote_process(
            target=target,
            remote_command=quote_linux_args([command, path]),
            timeout_seconds=timeout_seconds,
            expected_outputs=[],
            tool_id=command,
            side_effect_level="P3_remote_read",
        )
        return {
            **result,
            "requested_remote_path": requested_path,
            "resolved_remote_path": path,
            "remote_source_guard": "PASS",
        }
    raise ValueError("location must be local or remote")


def remote_pack(arguments: JsonDict) -> JsonDict:
    paths = [str(path) for path in arguments["paths"]]
    if not paths:
        raise ValueError("paths must not be empty")
    target = normalize_remote_target(optional_string(arguments.get("target")))
    archive_path = str(arguments["archive_path"])
    workdir = optional_string(arguments.get("workdir"))
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    resources = dict(arguments.get("resources") or {})
    expected_artifacts = [str(path) for path in arguments.get("expected_outputs") or []]
    if not expected_artifacts:
        expected_artifacts = [posixpath.basename(archive_path)]

    def requested_absolute_path(path: str) -> str:
        if path.startswith("/"):
            return posixpath.normpath(path)
        if not workdir:
            raise ValueError("remote_pack relative paths require workdir")
        return posixpath.normpath(posixpath.join(workdir, path))

    requested_workdir = posixpath.normpath(workdir) if workdir else None
    requested_archive_path = requested_absolute_path(archive_path)
    requested_source_paths = [requested_absolute_path(path) for path in paths]
    sensitive_source = next(
        (path for path in requested_source_paths if is_remote_sensitive_content_name(path)),
        None,
    )
    if sensitive_source:
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="remote_sensitive_content_forbidden",
            requested_remote_path=sensitive_source,
        )
    requested_remote_paths = [
        path
        for path in [requested_workdir, requested_archive_path, *requested_source_paths]
        if path
    ]
    for remote_path in requested_remote_paths:
        if blocker := remote_read_path_blocker(remote_path):
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker=blocker,
                requested_remote_path=remote_path,
            )
    candidate = canonical_remote_mutation_command(
        "remote_pack",
        target=target,
        archive_path=archive_path,
        paths=paths,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_pack",
        command_candidate=candidate,
        target=target,
        remote_paths=requested_remote_paths,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return block
    resolved_workdir: str | None = None
    if requested_workdir:
        workdir_result = resolve_remote_transfer_source(
            target,
            requested_workdir,
            timeout_seconds=timeout_seconds,
            scan_descendants=False,
        )
        if workdir_result.get("status") != "completed" or not workdir_result.get("path"):
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_workdir_resolution_failed",
                requested_remote_path=requested_workdir,
                resolve_result=workdir_result,
            )
        resolved_workdir = str(workdir_result["path"])
    archive_result = resolve_remote_transfer_destination(
        target,
        requested_archive_path,
        timeout_seconds=timeout_seconds,
    )
    if archive_result.get("status") != "completed" or not archive_result.get("path"):
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker="remote_destination_resolution_failed",
            requested_remote_path=requested_archive_path,
            resolve_result=archive_result,
        )
    resolved_archive_path = str(archive_result["path"])
    resolved_source_paths: list[str] = []
    for requested_source_path in requested_source_paths:
        source_result = resolve_remote_transfer_source(
            target,
            requested_source_path,
            timeout_seconds=timeout_seconds,
        )
        if source_result.get("status") != "completed" or not source_result.get("path"):
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_source_resolution_failed",
                requested_remote_path=requested_source_path,
                resolve_result=source_result,
            )
        resolved_source_paths.append(str(source_result["path"]))
    resolved_remote_paths = [
        path for path in [resolved_workdir, resolved_archive_path, *resolved_source_paths] if path
    ]
    for remote_path in resolved_remote_paths:
        if blocker := remote_read_path_blocker(remote_path):
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker=blocker,
                requested_archive_path=requested_archive_path,
                resolved_archive_path=resolved_archive_path,
                resolved_remote_path=remote_path,
            )
    resolved_block, _resolved_authorization = admit_remote_mutation(
        arguments,
        action="remote_pack",
        command_candidate=candidate,
        target=target,
        remote_paths=resolved_remote_paths,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P4_remote_file_write",
    )
    if resolved_block:
        return resolved_block
    lines = ["set -e"]
    command_paths = resolved_source_paths
    if resolved_workdir:
        if any(not remote_path_under(path, resolved_workdir) for path in resolved_source_paths):
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_pack_source_outside_workdir",
                resolved_workdir=resolved_workdir,
                resolved_source_paths=resolved_source_paths,
            )
        command_paths = [
            posixpath.relpath(path, resolved_workdir) for path in resolved_source_paths
        ]
        lines.append(f"cd {quote_linux(resolved_workdir)}")
    lines.append(quote_linux_args(["tar", "-czf", resolved_archive_path, *command_paths]))
    lines.append(quote_linux_args(["test", "-f", resolved_archive_path]))
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux("\n".join(lines)),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="tar",
        side_effect_level="P4_remote_file_write",
    )
    return {
        **result,
        "requested_archive_path": archive_path,
        "resolved_archive_path": resolved_archive_path,
        "resolved_source_paths": resolved_source_paths,
        "remote_destination_guard": "PASS",
    }


_VASP_COLLECT_AUTHORIZATION_CAPABILITY = object()


def _collect_vasp_artifacts_after_authorization(
    arguments: JsonDict, *, authorization: JsonDict
) -> JsonDict:
    return remote_collect_vasp_artifacts(
        {
            **arguments,
            "_authorization_capability": _VASP_COLLECT_AUTHORIZATION_CAPABILITY,
            "_authorization_receipt": authorization,
        }
    )


def _check_new_collection_manifest(path: Path, artifact_paths: Iterable[Path]) -> None:
    assert_no_reparse_path(Path(path.anchor), path)
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"cannot replace existing collection manifest: {path}")
    if any(
        path.is_relative_to(artifact) or artifact.is_relative_to(path)
        for artifact in artifact_paths
    ):
        raise ValueError("collection manifest conflicts with an artifact path")


def _copy_local_collection_entries(
    entries: Iterable[tuple[Path, Path]],
    *,
    source_root: Path,
    destination_root: Path,
    reserved_paths: tuple[Path, ...] = (),
) -> None:
    targets: dict[Path, Path] = {}
    directories: set[Path] = set()
    for source, destination in entries:
        source.relative_to(source_root)
        destination.relative_to(destination_root)
        assert_no_reparse_path(source_root, source)
        if source.is_dir() and destination.is_relative_to(source):
            raise ValueError("collection destination is inside its source directory")
        candidates = [source, *source.rglob("*")] if source.is_dir() else [source]
        for item in candidates:
            assert_no_reparse_path(source_root, item)
            if not item.is_file() and not item.is_dir():
                raise ValueError("collection source must be a regular file or directory")
            target = destination if item == source else destination / item.relative_to(source)
            if target == item:
                raise ValueError("collection source and destination are the same")
            if target in targets and targets[target] != item:
                raise ValueError("different collection sources map to one destination")
            targets[target] = item
            if item.is_dir():
                directories.add(target)
            directories.update(
                parent
                for parent in target.parents
                if parent != destination_root and parent.is_relative_to(destination_root)
            )
    if any(path in targets and not targets[path].is_dir() for path in directories):
        raise ValueError("collection file conflicts with a directory path")
    for path in reserved_paths:
        _check_new_collection_manifest(path, targets)
    for target in targets:
        assert_no_reparse_path(destination_root, target)
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"cannot replace existing collection destination: {target}")
    for path in directories:
        assert_no_reparse_path(destination_root, path)
        if path.exists() and not path.is_dir():
            raise FileExistsError(f"collection parent is not a directory: {path}")
    destination_root.mkdir(parents=True, exist_ok=True)
    for path in sorted(directories, key=lambda item: (len(item.parts), item.parts)):
        assert_no_reparse_path(destination_root, path)
        path.mkdir(exist_ok=True)
    for target, source in targets.items():
        if source.is_dir():
            continue
        assert_no_reparse_path(source_root, source)
        assert_no_reparse_path(destination_root, target)
        _copy_new_download_file(str(source), str(target))


def remote_collect_vasp_artifacts(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    remote_workdir = str(arguments["remote_workdir"])
    local_dir = Path(str(arguments["local_dir"])).resolve()
    artifact_names = [
        str(name) for name in arguments.get("artifact_names") or VASP_COLLECT_DEFAULT_ARTIFACTS
    ]
    if any(invalid_remote_artifact_pattern(name) for name in artifact_names):
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="invalid_artifact_pattern",
            artifact_names=artifact_names,
        )
    artifact_names = [posixpath.normpath(name.replace("\\", "/")) for name in artifact_names]
    if backend != "local":
        sensitive_artifact = next(
            (name for name in artifact_names if is_remote_sensitive_content_name(name)),
            None,
        )
        if sensitive_artifact:
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_sensitive_content_forbidden",
                artifact_name=sensitive_artifact,
            )
        if arguments.get("remote_temp_dir") is not None:
            return remote_policy_block(
                failure_class="remote_path_policy",
                blocker="remote_temp_dir_override_forbidden",
                remote_workdir=remote_workdir,
            )
    if backend != "local" and not bool(arguments.get("dry_run")):
        capability = arguments.get("_authorization_capability")
        capability_authorization = arguments.get("_authorization_receipt")
        if capability is _VASP_COLLECT_AUTHORIZATION_CAPABILITY and isinstance(
            capability_authorization, dict
        ):
            authorization = dict(capability_authorization)
            requested_paths = [
                normalize_remote_path_text(str(path))
                for path in authorization.get("requested_paths") or []
            ]
            artifact_request = [str(name) for name in authorization.get("artifact_request") or []]
            capability_valid = (
                authorization.get("status") == "authorized"
                and normalize_remote_path_text(remote_workdir) in requested_paths
                and all(name in artifact_request for name in artifact_names)
                and normalize_remote_target(optional_string(authorization.get("target")))
                == normalize_remote_target(optional_string(arguments.get("target")))
            )
            if not capability_valid:
                authorization = {
                    **authorization,
                    "status": "denied",
                    "blockers": ["authorization_capability_scope_mismatch"],
                }
        else:
            authorization = validate_remote_authorization(
                arguments, action="collect_vasp_artifacts"
            )
        if authorization.get("status") != "authorized":
            blockers = list(authorization.get("blockers") or [])
            if not blockers:
                blockers.append("authorization_ticket_required")
            return {
                "status": "BLOCK",
                "backend": backend,
                "remote_workdir": remote_workdir,
                "local_dir": str(local_dir),
                "blockers": blockers,
                "authorization": authorization,
                "side_effect_level": "P4_remote_file_write",
                "can_promote_to_success": False,
            }
        workdir_result = resolve_remote_transfer_source(
            optional_string(arguments.get("target")),
            remote_workdir,
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            scan_descendants=False,
        )
        if workdir_result.get("status") != "completed" or not workdir_result.get("path"):
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_workdir_resolution_failed",
                requested_remote_path=remote_workdir,
                resolve_result=workdir_result,
            )
        resolved_workdir = str(workdir_result["path"])
        path_scopes = [str(scope) for scope in authorization.get("path_scopes") or []]
        if not any(path_in_scope(resolved_workdir, scope) for scope in path_scopes):
            return remote_policy_block(
                failure_class="authorization_required",
                blocker="authorization_remote_path_out_of_scope",
                requested_remote_path=remote_workdir,
                resolved_remote_path=resolved_workdir,
                authorization=authorization,
            )
        authorization = {
            **authorization,
            "resolved_paths": [resolved_workdir],
            "resolved_scope_validation": "authorized",
        }
        remote_workdir = resolved_workdir
    local_dir.mkdir(parents=True, exist_ok=True)
    if backend == "local":
        source = Path(remote_workdir).resolve()
        artifacts = []
        present: dict[str, bool] = {}
        try:
            for name in artifact_names:
                assert_no_reparse_path(source, source / name)
                present[name] = (source / name).exists()
            _copy_local_collection_entries(
                ((source / name, local_dir / name) for name in artifact_names if present[name]),
                source_root=source,
                destination_root=local_dir,
            )
        except (OSError, ValueError) as exc:
            return {
                "status": "failed",
                "backend": backend,
                "blockers": [
                    "local_destination_exists"
                    if isinstance(exc, FileExistsError)
                    else "local_collection_failed"
                ],
                "collection_error": type(exc).__name__,
                "remote_workdir": str(source),
                "local_dir": str(local_dir),
                "artifacts": [],
            }
        for name in artifact_names:
            src = source / name
            dst = local_dir / name
            exists = present[name] and dst.exists()
            artifacts.append(
                {
                    "name": name,
                    "source": str(src),
                    "path": str(dst),
                    "exists": exists,
                    "sha256": file_sha256(dst) if exists and dst.is_file() else None,
                }
            )
        return {
            "status": "ok" if any(present.values()) else "failed",
            "backend": backend,
            "remote_workdir": str(source),
            "local_dir": str(local_dir),
            "artifacts": artifacts,
            "blockers": [] if any(present.values()) else ["missing_outputs"],
        }
    archive = local_dir / "remote_vasp_artifacts.tgz"
    remote_temp_dir = remote_workdir
    archive_template = remote_temp_dir.rstrip("/") + "/.chem_compute_vasp_artifacts.XXXXXX"
    if bool(arguments.get("dry_run")):
        requested_artifacts = [name for name in artifact_names]
        remote_paths_preview = " ".join(quote_linux(name) for name in requested_artifacts)
        pack_command_preview = "\n".join(
            [
                "set -e",
                f"archive=$(mktemp {quote_linux(archive_template)})",
                f"cd {quote_linux(remote_workdir)}",
                f'tar -czf "$archive" {remote_paths_preview}',
                'printf "%s\\n" "$archive"',
            ]
        )
        return {
            "status": "dry_run",
            "backend": backend,
            "remote_workdir": remote_workdir,
            "local_dir": str(local_dir),
            "artifacts": [
                {"name": name, "source": f"{remote_workdir.rstrip('/')}/{name}"}
                for name in requested_artifacts
            ],
            "remote_archive_strategy": "mktemp_cleanup",
            "remote_archive_template": archive_template,
            "would_cleanup_remote_archive": True,
            "would_write_workdir_archive": remote_path_under(remote_temp_dir, remote_workdir),
            "list_command_preview": None,
            "pack_command_preview": "bash -lc " + quote_linux(pack_command_preview),
        }
    list_command = "\n".join(
        [
            "set -e",
            f"cd {quote_linux(remote_workdir)}",
            "for p in "
            + " ".join(quote_linux(name) for name in artifact_names)
            + '; do [ -e "$p" ] && printf \'%s\\n\' "$p"; done',
        ]
    )
    list_result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(list_command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-list-vasp-artifacts",
        side_effect_level="P3_remote_read",
    )
    existing_remote_artifacts = [
        line.strip() for line in str(list_result.get("stdout") or "").splitlines() if line.strip()
    ]
    unexpected_artifact = next(
        (
            name
            for name in existing_remote_artifacts
            if name not in artifact_names or invalid_remote_artifact_pattern(name)
        ),
        None,
    )
    if unexpected_artifact:
        return remote_policy_block(
            failure_class="remote_read_policy",
            blocker="remote_artifact_listing_invalid",
            artifact_name=unexpected_artifact,
            list_result=list_result,
        )
    if not existing_remote_artifacts:
        return {
            "status": "missing_input",
            "backend": backend,
            "remote_workdir": remote_workdir,
            "local_dir": str(local_dir),
            "artifacts": [],
            "list_result": list_result,
        }
    resolved_artifact_paths: list[str] = []
    for name in existing_remote_artifacts:
        requested_artifact_path = posixpath.join(remote_workdir, name)
        artifact_result = resolve_remote_transfer_source(
            optional_string(arguments.get("target")),
            requested_artifact_path,
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        )
        if artifact_result.get("status") != "completed" or not artifact_result.get("path"):
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_artifact_resolution_failed",
                artifact_name=name,
                requested_remote_path=requested_artifact_path,
                resolve_result=artifact_result,
            )
        resolved_artifact_path = str(artifact_result["path"])
        if not remote_path_under(
            resolved_artifact_path, remote_workdir
        ) or is_remote_sensitive_content_name(resolved_artifact_path):
            return remote_policy_block(
                failure_class="remote_read_policy",
                blocker="remote_artifact_outside_workdir",
                artifact_name=name,
                requested_remote_path=requested_artifact_path,
                resolved_remote_path=resolved_artifact_path,
            )
        if not any(path_in_scope(resolved_artifact_path, scope) for scope in path_scopes):
            return remote_policy_block(
                failure_class="authorization_required",
                blocker="authorization_remote_path_out_of_scope",
                artifact_name=name,
                resolved_remote_path=resolved_artifact_path,
                authorization=authorization,
            )
        resolved_artifact_paths.append(resolved_artifact_path)
    authorization = {
        **authorization,
        "resolved_paths": [remote_workdir, *resolved_artifact_paths],
    }
    remote_paths = " ".join(quote_linux(name) for name in existing_remote_artifacts)
    pack_command = "\n".join(
        [
            "set -e",
            f"archive=$(mktemp {quote_linux(archive_template)})",
            f"cd {quote_linux(remote_workdir)}",
            f'tar -czf "$archive" {remote_paths}',
            'printf "%s\\n" "$archive"',
        ]
    )
    pack_result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(pack_command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 600),
        expected_outputs=[],
        tool_id="remote-pack-vasp-artifacts",
        side_effect_level="P4_remote_file_write",
    )
    if pack_result.get("status") != "completed":
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_pack_failed",
            pack_result=pack_result,
        )
    remote_archive_path = str(pack_result.get("stdout") or "").strip().splitlines()[-1:]
    remote_archive = remote_archive_path[0] if remote_archive_path else ""
    if not remote_archive:
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_missing",
            pack_result=pack_result,
        )
    if not remote_path_under(remote_archive, remote_workdir):
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_path_outside_workdir",
            remote_archive_path=remote_archive,
            remote_workdir=remote_workdir,
            pack_result=pack_result,
        )
    if (
        re.fullmatch(
            r"\.chem_compute_vasp_artifacts\.[A-Za-z0-9]+",
            posixpath.basename(remote_archive),
        )
        is None
    ):
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_name_invalid",
            remote_archive_path=remote_archive,
            pack_result=pack_result,
        )
    archive_result = resolve_remote_transfer_source(
        optional_string(arguments.get("target")),
        remote_archive,
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        scan_descendants=False,
    )
    if archive_result.get("status") != "completed" or not archive_result.get("path"):
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_resolution_failed",
            remote_archive_path=remote_archive,
            resolve_result=archive_result,
        )
    resolved_remote_archive = str(archive_result["path"])
    if (
        not remote_path_under(resolved_remote_archive, remote_workdir)
        or re.fullmatch(
            r"\.chem_compute_vasp_artifacts\.[A-Za-z0-9]+",
            posixpath.basename(resolved_remote_archive),
        )
        is None
    ):
        return remote_policy_block(
            failure_class="remote_archive_policy",
            blocker="remote_archive_path_outside_workdir",
            remote_archive_path=remote_archive,
            resolved_remote_archive_path=resolved_remote_archive,
            remote_workdir=remote_workdir,
        )
    remote_archive = resolved_remote_archive
    get_result = remote_transfer_get(
        {
            "target": arguments.get("target"),
            "remote_path": remote_archive,
            "local_path": str(archive),
            "allowed_local_root": str(local_dir),
            "method": "scp",
            "timeout_seconds": arguments.get("timeout_seconds") or 600,
        }
    )
    cleanup_result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(f"rm -f {quote_linux(remote_archive)}"),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id="remote-cleanup-vasp-artifact-archive",
        side_effect_level="P4_remote_file_write",
    )
    if get_result.get("status") != "completed" or not archive.is_file():
        return {
            "status": "failed",
            "backend": backend,
            "blockers": (
                list(get_result.get("blockers") or ["remote_archive_download_failed"])
                if get_result.get("status") != "completed"
                else ["downloaded_archive_missing"]
            ),
            "list_result": list_result,
            "pack_result": pack_result,
            "get_result": get_result,
            "cleanup_result": cleanup_result,
            "remote_paths": remote_paths,
            "remote_archive_path": remote_archive,
            "remote_archive_strategy": "mktemp_cleanup",
            "archive_path": str(archive),
            "artifacts": [],
        }
    artifacts = []
    try:
        with tarfile.open(archive, "r:gz") as handle:
            safe_extract_tar(
                handle,
                local_dir,
                expected_paths=existing_remote_artifacts,
                reserved_names=(archive.name,),
            )
        for name in existing_remote_artifacts:
            path = local_dir / name
            artifacts.append(
                {
                    "name": name,
                    "path": str(path),
                    "exists": path.exists(),
                    "sha256": file_sha256(path) if path.exists() and path.is_file() else None,
                }
            )
    except (OSError, ValueError, EOFError, tarfile.TarError) as exc:
        return {
            "status": "failed",
            "backend": backend,
            "blockers": [
                "local_destination_exists"
                if isinstance(exc, FileExistsError)
                else "archive_extraction_failed"
            ],
            "extraction_error": type(exc).__name__,
            "list_result": list_result,
            "pack_result": pack_result,
            "get_result": get_result,
            "cleanup_result": cleanup_result,
            "remote_paths": remote_paths,
            "remote_archive_path": remote_archive,
            "remote_archive_strategy": "mktemp_cleanup",
            "archive_path": str(archive),
            "artifacts": [],
        }
    return {
        "status": "ok" if get_result.get("status") == "completed" else "failed",
        "backend": backend,
        "list_result": list_result,
        "pack_result": pack_result,
        "get_result": get_result,
        "cleanup_result": cleanup_result,
        "remote_paths": remote_paths,
        "remote_archive_path": remote_archive,
        "remote_archive_strategy": "mktemp_cleanup",
        "archive_path": str(archive),
        "artifacts": artifacts,
    }


def transfer_collect_task_artifacts_with_hash(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    source_dir = str(arguments["source_dir"])
    local_dir = Path(str(arguments["local_dir"])).resolve()
    requested_manifest_path = Path(
        os.path.abspath(str(arguments.get("manifest_path") or local_dir / "artifact_manifest.json"))
    )
    manifest_path = requested_manifest_path.resolve()
    artifact_names = [str(name) for name in arguments.get("artifact_names") or []]
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    resources = dict(arguments.get("resources") or {})
    target = normalize_remote_target(optional_string(arguments.get("target")))
    if backend != "local":
        candidate = canonical_remote_mutation_command(
            "transfer_collect_task_artifacts_with_hash",
            backend=backend,
            target=target,
            source_dir=source_dir,
            local_dir=str(local_dir),
            artifact_names=artifact_names,
            manifest_path=str(manifest_path),
            timeout_seconds=timeout_seconds,
            resources=resources,
            expected_artifacts=artifact_names,
        )
        block, authorization = admit_remote_mutation(
            arguments,
            action="transfer_collect_task_artifacts_with_hash",
            command_candidate=candidate,
            target=target,
            remote_paths=[source_dir],
            timeout_seconds=timeout_seconds,
            expected_artifacts=artifact_names,
            side_effect_level="P4_remote_file_write",
        )
        if block:
            return block
    else:
        authorization = {"status": "not_applicable", "mode": "local"}
    try:
        effective_artifact_paths = (
            local_dir / posixpath.normpath(name.replace("\\", "/"))
            for name in artifact_names or VASP_COLLECT_DEFAULT_ARTIFACTS
        )
        _check_new_collection_manifest(requested_manifest_path, effective_artifact_paths)
    except (OSError, ValueError) as exc:
        return {
            "status": "BLOCK",
            "blockers": [
                "local_destination_exists"
                if isinstance(exc, FileExistsError)
                else "collection_manifest_conflict"
            ],
            "publication_error": type(exc).__name__,
            "authorization": authorization,
            "artifacts": [],
            "can_promote_to_success": False,
        }
    collect_arguments = {
        "backend": backend,
        "target": target,
        "remote_workdir": source_dir,
        "local_dir": str(local_dir),
        "artifact_names": artifact_names,
        "timeout_seconds": timeout_seconds,
        "resources": resources,
        "authorization_ticket": arguments.get("authorization_ticket"),
        "authorization_ticket_path": arguments.get("authorization_ticket_path"),
    }
    collected = (
        _collect_vasp_artifacts_after_authorization(
            collect_arguments,
            authorization=authorization,
        )
        if backend != "local"
        else remote_collect_vasp_artifacts(collect_arguments)
    )
    if collected.get("status") not in {"ok", "completed"}:
        return {
            "status": "BLOCK",
            "blockers": list(collected.get("blockers") or ["artifact_collection_failed"]),
            "collect_result": collected,
            "authorization": authorization,
            "can_promote_to_success": False,
        }
    collected_by_name = {
        str(item.get("name")): item
        for item in collected.get("artifacts", [])
        if isinstance(item, dict)
    }
    missing_names = [name for name in artifact_names if name not in collected_by_name]
    if missing_names:
        return {
            "status": "BLOCK",
            "blockers": [f"artifact_missing:{name}" for name in missing_names],
            "collect_result": collected,
            "authorization": authorization,
            "can_promote_to_success": False,
        }
    artifacts = []
    remote_hashes: dict[str, str] = {}
    hash_blockers: list[str] = []
    local_missing_names: list[str] = []
    remote_source_dir = str(collected.get("remote_workdir") or source_dir)
    for item in collected.get("artifacts", []):
        path = Path(str(item["path"]))
        if item.get("exists") is not False and path.exists() and path.is_file():
            local_sha256 = file_sha256(path)
            remote_sha256 = None
            if backend != "local":
                remote_path = posixpath.join(remote_source_dir, str(item["name"]))
                checksum = remote_checksum(
                    {
                        "location": "remote",
                        "target": target,
                        "path": remote_path,
                        "algorithm": "sha256",
                        "timeout_seconds": timeout_seconds,
                    }
                )
                raw_checksum = str(checksum.get("stdout") or "").strip().split()
                remote_sha256 = raw_checksum[0].lower() if raw_checksum else None
                if checksum.get("status") not in {"completed", "ok"} or remote_sha256 is None:
                    hash_blockers.append(f"remote_hash_read_failed:{item['name']}")
                elif remote_sha256 != local_sha256:
                    hash_blockers.append(f"remote_hash_mismatch:{item['name']}")
                if remote_sha256 is not None:
                    remote_hashes[str(item["name"])] = remote_sha256
            artifacts.append(
                {
                    "name": item["name"],
                    "path": str(path),
                    "size": path.stat().st_size,
                    "sha256": local_sha256,
                    "remote_sha256": remote_sha256,
                    "remote_hash_match": (
                        remote_sha256 == local_sha256 if remote_sha256 is not None else None
                    ),
                }
            )
        else:
            local_missing_names.append(str(item["name"]))
    hash_blockers.extend(f"local_artifact_missing:{name}" for name in local_missing_names)
    if hash_blockers:
        return {
            "status": "BLOCK",
            "blockers": list(dict.fromkeys(hash_blockers)),
            "artifacts": artifacts,
            "collect_result": collected,
            "authorization": authorization,
            "remote_hashes": remote_hashes,
            "can_promote_to_success": False,
        }
    manifest = {
        "backend": backend,
        "source_dir": source_dir,
        "local_dir": str(local_dir),
        "artifacts": artifacts,
        "remote_hashes": remote_hashes,
    }
    try:
        _check_new_collection_manifest(
            requested_manifest_path, (Path(str(item["path"])) for item in artifacts)
        )
        publish_new_bytes(manifest_path, json.dumps(manifest, indent=2).encode("utf-8"))
    except (OSError, ValueError) as exc:
        return {
            "status": "BLOCK",
            "blockers": [
                "local_destination_exists"
                if isinstance(exc, FileExistsError)
                else "collection_manifest_publish_failed"
            ],
            "publication_error": type(exc).__name__,
            "artifacts": [],
            "collect_result": collected,
            "authorization": authorization,
            "can_promote_to_success": False,
        }
    return {
        "status": "ok",
        "manifest_path": str(manifest_path),
        "artifacts": artifacts,
        "collect_result": collected,
        "authorization": authorization,
        "can_promote_to_success": False,
    }


def remote_stage_gaussian_bundle(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    source = Path(str(arguments["local_bundle_dir"])).resolve()
    remote_workdir = str(arguments["remote_workdir"])
    recursive = bool(arguments.get("recursive"))
    manifest_path = Path(
        str(arguments.get("manifest_path") or source / "gaussian_stage_manifest.json")
    ).resolve()
    if not source.exists():
        return gaussian_remote_boundary(
            {"blockers": ["missing_input"], "local_bundle_dir": str(source)},
            status="BLOCK",
            side_effect_level="P3_remote_file_write",
        )
    staged_files = gaussian_bundle_stage_files(source, recursive=recursive)
    if not any(file["relative_path"].lower().endswith((".gjf", ".com")) for file in staged_files):
        return gaussian_remote_boundary(
            {"blockers": ["gaussian_input_missing"], "local_bundle_dir": str(source)},
            status="BLOCK",
            side_effect_level="P3_remote_file_write",
        )
    if backend == "local":
        destination = Path(remote_workdir).resolve()
        if destination.exists() or destination.is_symlink():
            return gaussian_remote_boundary(
                {
                    "blockers": ["remote_stage_destination_exists"],
                    "remote_workdir": str(destination),
                },
                status="BLOCK",
                side_effect_level="P3_remote_file_write",
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".gaussian-stage.", dir=str(destination.parent)))
        try:
            for file in staged_files:
                name = str(file["relative_path"])
                src = source / name
                dst = staging / name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            os.replace(staging, destination)
            staging = None
        finally:
            if staging is not None:
                shutil.rmtree(staging, ignore_errors=True)
        files, readback_blockers = _gaussian_stage_readback_local(destination, staged_files)
        manifest = {
            "backend": backend,
            "source": str(source),
            "remote_workdir": str(destination),
            "files": files,
            "readback_verified": not readback_blockers,
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        write_text_lf(manifest_path, json.dumps(manifest, indent=2))
        return gaussian_remote_boundary(
            {
                **manifest,
                "manifest_path": str(manifest_path),
                "output_refs": [str(manifest_path)],
                "blockers": readback_blockers,
            },
            status="ok" if not readback_blockers else "BLOCK",
            side_effect_level="P3_remote_file_write",
        )
    authorization = validate_gaussian_authorization(arguments, action="stage_gaussian_bundle")
    if authorization.get("status") != "authorized":
        return gaussian_remote_boundary(
            {
                "blockers": ["authorization_ticket_required"],
                "authorization": authorization,
                "local_bundle_dir": str(source),
                "remote_workdir": remote_workdir,
            },
            status="BLOCK",
            side_effect_level="P3_remote_file_write",
        )
    with tempfile.TemporaryDirectory(prefix="chem_compute_gaussian_stage_") as temp_dir:
        archive_path = Path(temp_dir) / "gaussian_bundle.tgz"
        with tarfile.open(archive_path, "w:gz") as archive:
            for file in staged_files:
                name = str(file["relative_path"])
                archive.add(source / name, arcname=name)
        preflight_block, stage_transfer = _prepare_authorized_stage_transfer(
            arguments,
            local_path=archive_path,
            archive_name="gaussian_bundle.tgz",
            authorization=authorization,
        )
        if preflight_block:
            return gaussian_remote_boundary(
                {
                    **preflight_block,
                    "remote_workdir": remote_workdir,
                },
                status="BLOCK",
                side_effect_level="P3_remote_file_write",
            )
        if stage_transfer is None:
            raise RuntimeError("stage transfer preflight returned no receipt")
        resolved_remote_workdir = stage_transfer.resolved_workdir
        remote_archive = stage_transfer.transfer.resolved_remote_path
        mkdir_result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc "
            + quote_linux(
                "\n".join(
                    [
                        "set -euo pipefail",
                        f"mkdir -p -- {quote_linux(posixpath.dirname(resolved_remote_workdir.rstrip('/')) or '/')}",
                        f"if [ -e {quote_linux(resolved_remote_workdir)} ] || [ -L {quote_linux(resolved_remote_workdir)} ]; then",
                        "  printf 'gaussian_stage_block|remote_stage_destination_exists\\n' >&2",
                        "  exit 73",
                        "fi",
                        f"mkdir -- {quote_linux(resolved_remote_workdir)}",
                    ]
                )
            ),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-gaussian-stage-mkdir",
            side_effect_level="P3_remote_file_write",
        )
        put_result = (
            _execute_remote_transfer_put(stage_transfer.transfer)
            if mkdir_result.get("status") == "completed"
            else {"status": "skipped", "reason": "remote_stage_mkdir_failed"}
        )
    unpack_result = (
        run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc "
            + quote_linux(
                "\n".join(
                    [
                        "set -euo pipefail",
                        f"mkdir -p {quote_linux(resolved_remote_workdir)}",
                        f"tar -xzf {quote_linux(remote_archive)} -C {quote_linux(resolved_remote_workdir)}",
                        f"rm -f -- {quote_linux(remote_archive)}",
                    ]
                )
            ),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-gaussian-stage-unpack",
            side_effect_level="P3_remote_file_write",
        )
        if put_result.get("status") == "completed"
        else {"status": "skipped", "reason": "remote_stage_transfer_failed"}
    )
    readback_result: JsonDict = {"status": "skipped", "reason": "remote_stage_transfer_failed"}
    readback_files: list[JsonDict] = []
    readback_blockers: list[str] = []
    if unpack_result.get("status") == "completed":
        readback_result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc "
            + quote_linux(
                _build_gaussian_stage_readback_command(resolved_remote_workdir, staged_files)
            ),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-gaussian-stage-readback",
            side_effect_level="P3_remote_read",
        )
        readback_files, readback_blockers = _parse_gaussian_stage_readback(
            readback_result, staged_files
        )
    if mkdir_result.get("status") != "completed":
        readback_blockers.append("remote_stage_destination_create_failed")
    if put_result.get("status") != "completed":
        readback_blockers.append("remote_stage_transfer_failed")
    if unpack_result.get("status") != "completed":
        readback_blockers.append("remote_stage_unpack_failed")
    manifest = {
        "backend": backend,
        "source": str(source),
        "remote_workdir": resolved_remote_workdir,
        "requested_remote_workdir": remote_workdir,
        "files": readback_files,
        "mkdir_status": mkdir_result.get("status"),
        "put_status": put_result.get("status"),
        "unpack_status": unpack_result.get("status"),
        "readback_status": readback_result.get("status"),
        "readback_verified": not readback_blockers,
        "authorization": stage_transfer.authorization,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    write_text_lf(manifest_path, json.dumps(manifest, indent=2))
    ok = (
        mkdir_result.get("status") == "completed"
        and put_result.get("status") == "completed"
        and unpack_result.get("status") == "completed"
    )
    return gaussian_remote_boundary(
        {
            **manifest,
            "manifest_path": str(manifest_path),
            "mkdir_result": mkdir_result,
            "put_result": put_result,
            "unpack_result": unpack_result,
            "readback_result": readback_result,
            "blockers": list(dict.fromkeys(readback_blockers)),
            "output_refs": [str(manifest_path)],
        },
        status="ok" if ok and not readback_blockers else "BLOCK",
        side_effect_level="P3_remote_file_write",
    )


VASP_INPUT_BUNDLE_FILES = ("INCAR", "KPOINTS", "POSCAR", "POTCAR")


def _vasp_materialization_files(source: Path) -> list[JsonDict]:
    files: list[JsonDict] = []
    for name in VASP_INPUT_BUNDLE_FILES:
        path = source / name
        if not path.is_file() or path.is_symlink():
            continue
        files.append(
            {
                "name": name,
                "relative_path": name,
                "source": str(path),
                "byte_size": path.stat().st_size,
                "sha256": file_sha256(path),
            }
        )
    return files


def _vasp_materialization_local_readback(
    destination: Path, expected_files: list[JsonDict]
) -> tuple[list[JsonDict], list[str]]:
    files: list[JsonDict] = []
    blockers: list[str] = []
    expected_names = {str(item["relative_path"]): item for item in expected_files}
    for relative_path, expected in expected_names.items():
        path = destination / relative_path
        exists = path.is_file() and not path.is_symlink()
        actual_size = path.stat().st_size if exists else None
        actual_sha256 = file_sha256(path) if exists else None
        record = {
            "name": relative_path,
            "relative_path": relative_path,
            "path": str(path),
            "byte_size": actual_size,
            "sha256": actual_sha256,
            "expected_byte_size": int(expected["byte_size"]),
            "expected_sha256": str(expected["sha256"]),
        }
        files.append(record)
        if not exists:
            blockers.append(f"vasp_materialization_file_missing:{relative_path}")
        elif actual_size != int(expected["byte_size"]):
            blockers.append(f"vasp_materialization_byte_size_mismatch:{relative_path}")
        elif actual_sha256 != str(expected["sha256"]):
            blockers.append(f"vasp_materialization_sha256_mismatch:{relative_path}")
    return files, list(dict.fromkeys(blockers))


def _build_vasp_materialization_readback_command(
    remote_workdir: str, expected_files: list[JsonDict]
) -> str:
    names = " ".join(quote_linux(str(item["relative_path"])) for item in expected_files)
    return "\n".join(
        [
            "set -euo pipefail",
            f"cd -- {quote_linux(remote_workdir)}",
            "for relative_path in " + names + "; do",
            '  if [ ! -f "$relative_path" ] || [ -L "$relative_path" ]; then',
            "    printf 'vasp_materialization_readback_block|missing|%s\\n' \"$relative_path\" >&2",
            "    exit 74",
            "  fi",
            '  byte_size=$(wc -c < "$relative_path" | tr -d "[:space:]")',
            "  content_sha256=$(sha256sum -- \"$relative_path\" | awk '{print $1}')",
            '  printf "%s\\t%s\\t%s\\n" "$relative_path" "$byte_size" "$content_sha256"',
            "done",
        ]
    )


def _parse_vasp_materialization_readback(
    result: JsonDict, expected_files: list[JsonDict]
) -> tuple[list[JsonDict], list[str]]:
    expected = {str(item["relative_path"]): item for item in expected_files}
    files: list[JsonDict] = []
    blockers: list[str] = []
    if result.get("status") not in {"completed", "ok"}:
        blockers.append("vasp_materialization_readback_failed")
    for raw_line in str(result.get("stdout") or "").splitlines():
        parts = raw_line.split("\t")
        if len(parts) != 3:
            continue
        relative_path, raw_size, actual_sha256 = parts
        if relative_path not in expected:
            blockers.append(f"vasp_materialization_unexpected_file:{relative_path}")
            continue
        try:
            byte_size = int(raw_size)
        except ValueError:
            blockers.append(f"vasp_materialization_invalid_size:{relative_path}")
            continue
        item = expected[relative_path]
        expected_size = int(item["byte_size"])
        expected_sha256 = str(item["sha256"])
        files.append(
            {
                "name": relative_path,
                "relative_path": relative_path,
                "byte_size": byte_size,
                "sha256": actual_sha256,
                "expected_byte_size": expected_size,
                "expected_sha256": expected_sha256,
            }
        )
        if byte_size != expected_size:
            blockers.append(f"vasp_materialization_byte_size_mismatch:{relative_path}")
        if actual_sha256 != expected_sha256:
            blockers.append(f"vasp_materialization_sha256_mismatch:{relative_path}")
    observed = {str(item["relative_path"]) for item in files}
    for relative_path in expected:
        if relative_path not in observed:
            blockers.append(f"vasp_materialization_file_missing:{relative_path}")
    return files, list(dict.fromkeys(blockers))


def materialize_vasp_input_bundle(arguments: JsonDict) -> JsonDict:
    """Write an approved VASP input bundle once and verify every byte before success."""
    backend = str(arguments.get("backend") or "remote").lower()
    source = Path(str(arguments["local_bundle_dir"])).expanduser().resolve()
    requested_workdir = str(arguments["remote_workdir"])
    manifest_path = Path(str(arguments["manifest_path"])).expanduser().resolve()
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    if not source.is_dir():
        return remote_policy_block(
            failure_class="vasp_materialization_input_policy",
            blocker="vasp_materialization_source_missing",
            local_bundle_dir=str(source),
            side_effect_level="P4_remote_file_write"
            if backend != "local"
            else "P2_local_file_write",
        )
    expected_files = _vasp_materialization_files(source)
    missing = [
        name
        for name in VASP_INPUT_BUNDLE_FILES
        if name not in {item["name"] for item in expected_files}
    ]
    if missing:
        return remote_policy_block(
            failure_class="vasp_materialization_input_policy",
            blocker="vasp_materialization_required_file_missing",
            missing_files=missing,
            side_effect_level="P4_remote_file_write"
            if backend != "local"
            else "P2_local_file_write",
        )
    bundle_descriptor = [
        {
            "name": str(item["name"]),
            "byte_size": int(item["byte_size"]),
            "sha256": str(item["sha256"]),
        }
        for item in expected_files
    ]
    bundle_hash = hashlib.sha256(
        json.dumps(bundle_descriptor, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    generated_refs = {
        "input_bundle_ref": f"input-bundle:{bundle_hash}",
        "input_bundle_manifest_ref": f"input-manifest:{bundle_hash}",
        "input_bundle_gate_ref": f"input-gate:{bundle_hash}",
    }
    gate_status = str(arguments.get("input_bundle_gate_status") or "PASS").upper()
    if gate_status not in {"PASS", "OK"}:
        return remote_policy_block(
            failure_class="vasp_materialization_authority",
            blocker="vasp_materialization_input_bundle_gate_required",
            side_effect_level="P4_remote_file_write"
            if backend != "local"
            else "P2_local_file_write",
        )
    refs = {
        name: optional_string(arguments.get(name)) or generated_refs[name]
        for name in ["input_bundle_ref", "input_bundle_manifest_ref", "input_bundle_gate_ref"]
    }

    if backend == "local":
        destination = Path(requested_workdir).expanduser().resolve()
        if destination.exists() or destination.is_symlink():
            return remote_policy_block(
                failure_class="vasp_materialization_destination_policy",
                blocker="vasp_materialization_destination_exists",
                remote_workdir=str(destination),
                side_effect_level="P2_local_file_write",
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(
            tempfile.mkdtemp(prefix=".vasp-materialization.", dir=str(destination.parent))
        )
        try:
            for item in expected_files:
                shutil.copy2(
                    source / str(item["relative_path"]), staging / str(item["relative_path"])
                )
            os.replace(staging, destination)
            staging = None
        finally:
            if staging is not None:
                shutil.rmtree(staging, ignore_errors=True)
        readback_files, readback_blockers = _vasp_materialization_local_readback(
            destination, expected_files
        )
        manifest = {
            "contract_version": "chem_compute_vasp.remote_materialization.v1",
            "backend": backend,
            "source": str(source),
            "remote_workdir": str(destination),
            "files": readback_files,
            "readback_verified": not readback_blockers,
            "input_bundle_refs": refs,
            "materialization_performed": not readback_blockers,
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        write_text_lf(manifest_path, json.dumps(manifest, indent=2))
        return {
            **manifest,
            "status": "ok" if not readback_blockers else "BLOCK",
            "manifest_path": str(manifest_path),
            "blockers": readback_blockers,
            "side_effect_level": "P2_local_file_write",
            "can_promote_to_success": False,
        }

    target = normalize_remote_target(optional_string(arguments.get("target")))
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    authorization = (
        validate_authorization_ticket_scope(
            ticket_path=ticket_path or "",
            command_candidates=["vasp_materialize_input_bundle"],
            target=target,
            remote_paths=[requested_workdir],
            resources=dict(arguments.get("resources") or {}),
            expected_artifacts=list(VASP_INPUT_BUNDLE_FILES),
            require_exact_command=False,
        )
        if ticket_path
        else validate_project_lease_scope(
            arguments,
            target=target,
            engine="vasp",
            operation="prepare",
            remote_paths=[requested_workdir],
        )
    )
    if authorization.get("status") != "authorized":
        return remote_policy_block(
            failure_class="authorization_required",
            blocker="authorization_ticket_required"
            if not authorization.get("blockers")
            else str(authorization["blockers"][0]),
            authorization=authorization,
            remote_workdir=requested_workdir,
            side_effect_level="P4_remote_file_write",
        )

    with tempfile.TemporaryDirectory(prefix="chem_compute_vasp_stage_") as temp_dir:
        archive_path = Path(temp_dir) / "vasp_input_bundle.tgz"
        with tarfile.open(archive_path, "w:gz") as archive:
            for item in expected_files:
                archive.add(
                    source / str(item["relative_path"]),
                    arcname=str(item["relative_path"]),
                    recursive=False,
                )
        preflight_block, stage_transfer = _prepare_authorized_stage_transfer(
            {**arguments, "remote_workdir": requested_workdir},
            local_path=archive_path,
            archive_name="vasp_input_bundle.tgz",
            authorization=authorization,
        )
        if preflight_block or stage_transfer is None:
            return preflight_block or remote_policy_block(
                failure_class="remote_path_policy",
                blocker="vasp_materialization_transfer_preflight_failed",
                side_effect_level="P4_remote_file_write",
            )
        resolved_workdir = stage_transfer.resolved_workdir
        remote_archive = stage_transfer.transfer.resolved_remote_path
        mkdir_result = run_remote_process(
            target=target,
            remote_command="bash -lc "
            + quote_linux(
                "\n".join(
                    [
                        "set -euo pipefail",
                        f"mkdir -p -- {quote_linux(posixpath.dirname(resolved_workdir.rstrip('/')) or '/')}",
                        f"if [ -e {quote_linux(resolved_workdir)} ] || [ -L {quote_linux(resolved_workdir)} ]; then",
                        "  printf 'vasp_materialization_block|destination_exists\\n' >&2",
                        "  exit 73",
                        "fi",
                        f"mkdir -- {quote_linux(resolved_workdir)}",
                    ]
                )
            ),
            timeout_seconds=timeout_seconds,
            tool_id="remote-vasp-materialization-mkdir",
            side_effect_level="P4_remote_file_write",
        )
        put_result = (
            _execute_remote_transfer_put(stage_transfer.transfer)
            if mkdir_result.get("status") == "completed"
            else {"status": "skipped"}
        )
        unpack_result = (
            run_remote_process(
                target=target,
                remote_command="bash -lc "
                + quote_linux(
                    "\n".join(
                        [
                            "set -euo pipefail",
                            f"tar -xzf {quote_linux(remote_archive)} -C {quote_linux(resolved_workdir)}",
                            f"rm -f -- {quote_linux(remote_archive)}",
                        ]
                    )
                ),
                timeout_seconds=timeout_seconds,
                tool_id="remote-vasp-materialization-unpack",
                side_effect_level="P4_remote_file_write",
            )
            if put_result.get("status") == "completed"
            else {"status": "skipped"}
        )
    readback_result = (
        run_remote_process(
            target=target,
            remote_command="bash -lc "
            + quote_linux(
                _build_vasp_materialization_readback_command(resolved_workdir, expected_files)
            ),
            timeout_seconds=timeout_seconds,
            tool_id="remote-vasp-materialization-readback",
            side_effect_level="P3_remote_read",
        )
        if unpack_result.get("status") == "completed"
        else {"status": "skipped"}
    )
    readback_files, readback_blockers = _parse_vasp_materialization_readback(
        readback_result, expected_files
    )
    if mkdir_result.get("status") != "completed":
        readback_blockers.append("vasp_materialization_destination_create_failed")
    if put_result.get("status") != "completed":
        readback_blockers.append("vasp_materialization_transfer_failed")
    if unpack_result.get("status") != "completed":
        readback_blockers.append("vasp_materialization_unpack_failed")
    manifest = {
        "contract_version": "chem_compute_vasp.remote_materialization.v1",
        "backend": backend,
        "source": str(source),
        "remote_workdir": resolved_workdir,
        "requested_remote_workdir": requested_workdir,
        "files": readback_files,
        "readback_verified": not readback_blockers,
        "input_bundle_refs": refs,
        "authorization": stage_transfer.authorization,
        "mkdir_status": mkdir_result.get("status"),
        "put_status": put_result.get("status"),
        "unpack_status": unpack_result.get("status"),
        "readback_status": readback_result.get("status"),
        "materialization_performed": not readback_blockers,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    write_text_lf(manifest_path, json.dumps(manifest, indent=2))
    return {
        **manifest,
        "status": "ok" if not readback_blockers else "BLOCK",
        "manifest_path": str(manifest_path),
        "blockers": list(dict.fromkeys(readback_blockers)),
        "mkdir_result": mkdir_result,
        "put_result": put_result,
        "unpack_result": unpack_result,
        "readback_result": readback_result,
        "side_effect_level": "P4_remote_file_write",
        "can_promote_to_success": False,
    }


def remote_collect_gaussian_outputs(arguments: JsonDict) -> JsonDict:
    return collect_named_or_glob_artifacts(
        arguments,
        default_artifacts=GAUSSIAN_COLLECT_DEFAULT_ARTIFACTS,
        manifest_name="gaussian_collect_manifest.json",
    )


def gaussian_bundle_stage_files(source: Path, *, recursive: bool) -> list[JsonDict]:
    allowed_suffixes = {".gjf", ".com", ".chk", ".fchk", ".wfn", ".wfx", ".txt", ".sh", ".json"}
    candidates = source.rglob("*") if recursive else source.iterdir()
    files: list[JsonDict] = []
    for item in sorted(candidates):
        if not item.is_file() or item.suffix.lower() not in allowed_suffixes:
            continue
        relative = item.relative_to(source).as_posix()
        files.append(
            {
                "name": item.name,
                "relative_path": relative,
                "source": str(item),
                "byte_size": item.stat().st_size,
                "sha256": file_sha256(item),
            }
        )
    return files


def _gaussian_stage_readback_local(
    destination: Path, expected_files: list[JsonDict]
) -> tuple[list[JsonDict], list[str]]:
    files: list[JsonDict] = []
    blockers: list[str] = []
    for expected in expected_files:
        relative_path = str(expected["relative_path"]).replace("\\", "/")
        path = destination / relative_path
        expected_size = int(expected["byte_size"])
        expected_sha256 = str(expected["sha256"])
        exists = path.is_file()
        actual_size = path.stat().st_size if exists else None
        actual_sha256 = file_sha256(path) if exists else None
        record = {
            "name": Path(relative_path).name,
            "relative_path": relative_path,
            "path": str(path),
            "byte_size": actual_size,
            "sha256": actual_sha256,
            "expected_byte_size": expected_size,
            "expected_sha256": expected_sha256,
        }
        files.append(record)
        if not exists:
            blockers.append(f"remote_stage_file_missing:{relative_path}")
        elif actual_size != expected_size:
            blockers.append(f"remote_stage_byte_size_mismatch:{relative_path}")
        elif actual_sha256 != expected_sha256:
            blockers.append(f"remote_stage_sha256_mismatch:{relative_path}")
    return files, list(dict.fromkeys(blockers))


def _build_gaussian_stage_readback_command(
    remote_workdir: str, expected_files: list[JsonDict]
) -> str:
    names = " ".join(quote_linux(str(item["relative_path"])) for item in expected_files)
    return "\n".join(
        [
            "set -euo pipefail",
            f"cd -- {quote_linux(remote_workdir)}",
            "for relative_path in " + names + "; do",
            '  if [ ! -f "$relative_path" ]; then',
            "    printf 'gaussian_stage_readback_block|missing|%s\\n' \"$relative_path\" >&2",
            "    exit 74",
            "  fi",
            '  byte_size=$(wc -c < "$relative_path" | tr -d "[:space:]")',
            "  content_sha256=$(sha256sum -- \"$relative_path\" | awk '{print $1}')",
            '  printf "%s\\t%s\\t%s\\n" "$relative_path" "$byte_size" "$content_sha256"',
            "done",
        ]
    )


def _parse_gaussian_stage_readback(
    result: JsonDict, expected_files: list[JsonDict]
) -> tuple[list[JsonDict], list[str]]:
    expected = {str(item["relative_path"]).replace("\\", "/"): item for item in expected_files}
    files: list[JsonDict] = []
    blockers: list[str] = []
    if result.get("status") not in {"completed", "ok"}:
        blockers.append("remote_stage_readback_failed")
    for raw_line in str(result.get("stdout") or "").splitlines():
        parts = raw_line.split("\t")
        if len(parts) != 3:
            continue
        relative_path, raw_size, actual_sha256 = parts
        relative_path = relative_path.replace("\\", "/")
        if relative_path not in expected:
            blockers.append(f"remote_stage_readback_unexpected_file:{relative_path}")
            continue
        try:
            byte_size = int(raw_size)
        except ValueError:
            blockers.append(f"remote_stage_readback_invalid_size:{relative_path}")
            continue
        item = expected[relative_path]
        expected_size = int(item["byte_size"])
        expected_sha256 = str(item["sha256"])
        files.append(
            {
                "name": Path(relative_path).name,
                "relative_path": relative_path,
                "byte_size": byte_size,
                "sha256": actual_sha256,
                "expected_byte_size": expected_size,
                "expected_sha256": expected_sha256,
            }
        )
        if byte_size != expected_size:
            blockers.append(f"remote_stage_byte_size_mismatch:{relative_path}")
        if actual_sha256 != expected_sha256:
            blockers.append(f"remote_stage_sha256_mismatch:{relative_path}")
    observed = {str(item["relative_path"]) for item in files}
    for relative_path in expected:
        if relative_path not in observed:
            blockers.append(f"remote_stage_file_missing:{relative_path}")
    return files, list(dict.fromkeys(blockers))


def gaussian_artifact_role(name: str) -> str:
    lower = name.lower()
    if lower.endswith(".log"):
        return "log"
    if lower.endswith(".out"):
        return "stdout"
    if lower.endswith(".err"):
        return "stderr"
    if lower.endswith(".chk"):
        return "checkpoint"
    if lower.endswith(".fchk"):
        return "formatted_checkpoint"
    if lower.endswith(".cube"):
        return "cube"
    if lower.endswith((".wfn", ".wfx")):
        return "wavefunction"
    if lower.startswith("fort."):
        return "fort"
    return "artifact"


def remote_gaussian_hash_check(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    requested_path = str(arguments["path"])
    result = remote_checksum(
        {
            "target": arguments.get("target"),
            "location": "local" if backend == "local" else "remote",
            "path": requested_path,
            "algorithm": arguments.get("algorithm") or "sha256",
            "timeout_seconds": arguments.get("timeout_seconds") or 120,
        }
    )
    return gaussian_remote_boundary(
        {
            "hash": result,
            "path": result.get("resolved_remote_path") or requested_path,
            "requested_path": requested_path,
            "blockers": list(result.get("blockers") or []),
        },
        status="ok" if result.get("status") in {"ok", "completed"} else "BLOCK",
        side_effect_level="P0_readonly" if backend == "local" else "P3_remote_read",
    )


def collect_named_or_glob_artifacts(
    arguments: JsonDict, *, default_artifacts: list[str], manifest_name: str
) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    source_dir = str(arguments["remote_workdir"])
    local_dir = Path(str(arguments["local_dir"])).resolve()
    artifact_names = [str(name) for name in arguments.get("artifact_names") or default_artifacts]
    recursive = bool(arguments.get("recursive"))
    if any(invalid_remote_artifact_pattern(name) for name in artifact_names):
        return gaussian_remote_boundary(
            {"blockers": ["invalid_artifact_pattern"], "artifact_names": artifact_names},
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    if backend == "local":
        local_dir.mkdir(parents=True, exist_ok=True)
        source = Path(source_dir).resolve()
        artifacts = []
        blockers = []
        manifest_path = local_dir / manifest_name
        planned: dict[Path, tuple[Path, str, bool]] = {}
        try:
            _check_new_collection_manifest(manifest_path, ())
            if not source.exists() or not source.is_dir():
                blockers.append("source_dir_missing")
            else:
                for pattern in artifact_names:
                    globber = source.rglob if recursive else source.glob
                    matches = (
                        list(globber(pattern))
                        if any(ch in pattern for ch in "*?[]")
                        else [source / pattern]
                    )
                    for src in matches:
                        assert_no_reparse_path(source, src)
                        relative_source = src.relative_to(source).as_posix()
                        dst = local_dir / relative_source if recursive else local_dir / src.name
                        if dst in planned and planned[dst][0] != src:
                            raise ValueError("different collection sources map to one destination")
                        planned[dst] = (src, relative_source, src.is_file())
            _check_new_collection_manifest(manifest_path, planned)
            _copy_local_collection_entries(
                ((src, dst) for dst, (src, _, present) in planned.items() if present),
                source_root=source,
                destination_root=local_dir,
                reserved_paths=(manifest_path,),
            )
            for dst, (src, relative_source, present) in planned.items():
                exists = present and dst.is_file()
                artifacts.append(
                    {
                        "name": src.name,
                        "role": gaussian_artifact_role(src.name),
                        "source": str(src),
                        "relative_source": relative_source,
                        "path": str(dst),
                        "exists": exists,
                        "sha256": file_sha256(dst) if exists else None,
                    }
                )
        except (OSError, ValueError) as exc:
            return gaussian_remote_boundary(
                {
                    "backend": backend,
                    "source_dir": str(source),
                    "local_dir": str(local_dir),
                    "recursive": recursive,
                    "artifacts": [],
                    "blockers": [
                        "local_destination_exists"
                        if isinstance(exc, FileExistsError)
                        else "local_collection_failed"
                    ],
                    "collection_error": type(exc).__name__,
                },
                status="BLOCK",
                side_effect_level="P2_local_file_write",
            )
        if not any(bool(artifact.get("exists")) for artifact in artifacts):
            blockers.append("missing_outputs")
        manifest = {
            "backend": backend,
            "source_dir": str(source),
            "local_dir": str(local_dir),
            "recursive": recursive,
            "artifacts": artifacts,
        }
        try:
            publish_new_bytes(manifest_path, json.dumps(manifest, indent=2).encode("utf-8"))
        except OSError as exc:
            return gaussian_remote_boundary(
                {
                    **manifest,
                    "artifacts": [],
                    "blockers": [
                        "local_destination_exists"
                        if isinstance(exc, FileExistsError)
                        else "collection_manifest_publish_failed"
                    ],
                    "publication_error": type(exc).__name__,
                },
                status="BLOCK",
                side_effect_level="P2_local_file_write",
            )
        return gaussian_remote_boundary(
            {
                **manifest,
                "blockers": blockers,
                "manifest_path": str(manifest_path),
                "output_refs": [str(manifest_path)],
            },
            status="BLOCK" if blockers else "ok",
            side_effect_level="P2_local_file_write",
        )
    target = normalize_remote_target(optional_string(arguments.get("target")))
    timeout_seconds = int(arguments.get("timeout_seconds") or 600)
    resources = dict(arguments.get("resources") or {})
    candidate = canonical_remote_mutation_command(
        "remote_collect_gaussian_outputs",
        backend=backend,
        target=target,
        remote_workdir=source_dir,
        local_dir=str(local_dir),
        artifact_names=artifact_names,
        recursive=recursive,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=artifact_names,
    )
    block, authorization = admit_remote_mutation(
        arguments,
        action="remote_collect_gaussian_outputs",
        command_candidate=candidate,
        target=target,
        remote_paths=[source_dir],
        timeout_seconds=timeout_seconds,
        expected_artifacts=artifact_names,
        side_effect_level="P4_remote_file_write",
    )
    if block:
        return gaussian_remote_boundary(
            {
                "blockers": list(block.get("blockers") or []),
                "authorization": block.get("authorization"),
                "command_candidate": candidate,
            },
            status="BLOCK",
            side_effect_level="P4_remote_file_write",
        )
    resolve_result = resolve_remote_transfer_source(
        target,
        source_dir,
        timeout_seconds=timeout_seconds,
    )
    if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
        return gaussian_remote_boundary(
            {
                "blockers": ["remote_source_dir_resolution_failed"],
                "source_dir": source_dir,
                "resolve_result": resolve_result,
            },
            status="BLOCK",
            side_effect_level="P3_remote_read",
        )
    requested_source_dir = source_dir
    source_dir = str(resolve_result["path"])
    resolved_block, authorization = admit_remote_mutation(
        arguments,
        action="remote_collect_gaussian_outputs",
        command_candidate=candidate,
        target=target,
        remote_paths=[source_dir],
        timeout_seconds=timeout_seconds,
        expected_artifacts=artifact_names,
        side_effect_level="P4_remote_file_write",
    )
    if resolved_block:
        return gaussian_remote_boundary(
            {
                "blockers": list(resolved_block.get("blockers") or []),
                "authorization": resolved_block.get("authorization"),
                "requested_source_dir": requested_source_dir,
                "source_dir": source_dir,
            },
            status="BLOCK",
            side_effect_level="P4_remote_file_write",
        )
    local_dir.mkdir(parents=True, exist_ok=True)
    list_script = "\n".join(
        [
            "set -e",
            f"cd {quote_linux(source_dir)}",
            "shopt -s nullglob",
            (
                "find . -type f \\( "
                + " -o ".join(f"-name {quote_linux(name)}" for name in artifact_names)
                + " \\) -printf '%P\\n'"
                if recursive
                else "patterns=("
                + " ".join(quote_linux(name) for name in artifact_names)
                + '); for pattern in "${patterns[@]}"; do for p in $pattern; do [ -f "$p" ] && printf \'%s\\n\' "$p"; done; done'
            ),
        ]
    )
    list_result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(list_script),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="remote-list-gaussian-artifacts",
        side_effect_level="P3_remote_read",
    )
    existing = [
        line.strip() for line in str(list_result.get("stdout") or "").splitlines() if line.strip()
    ]
    if not existing:
        return gaussian_remote_boundary(
            {"blockers": ["missing_outputs"], "list_result": list_result, "artifacts": []},
            status="BLOCK",
            side_effect_level="P3_remote_read",
        )
    archive = local_dir / "remote_gaussian_artifacts.tgz"
    remote_archive = f"{source_dir.rstrip('/')}/chem_compute_gaussian_artifacts.tgz"
    pack_result = remote_pack(
        {
            "target": target,
            "archive_path": remote_archive,
            "paths": existing,
            "workdir": source_dir,
            "timeout_seconds": timeout_seconds,
            "expected_outputs": [posixpath.basename(remote_archive)],
            "resources": resources,
            "authorization_ticket": arguments.get("authorization_ticket"),
            "authorization_ticket_path": arguments.get("authorization_ticket_path"),
        }
    )
    if pack_result.get("status") not in {"completed", "ok"}:
        return gaussian_remote_boundary(
            {
                "blockers": list(pack_result.get("blockers") or ["remote_pack_failed"]),
                "list_result": list_result,
                "pack_result": pack_result,
                "artifacts": [],
                "authorization": authorization,
            },
            status="BLOCK",
            side_effect_level="P4_remote_file_write",
        )
    get_result = remote_transfer_get(
        {
            "target": target,
            "remote_path": remote_archive,
            "local_path": str(archive),
            "allowed_local_root": str(local_dir),
            "method": "scp",
            "timeout_seconds": timeout_seconds,
        }
    )
    if get_result.get("status") != "completed" or not archive.is_file():
        return gaussian_remote_boundary(
            {
                "backend": backend,
                "source_dir": source_dir,
                "requested_source_dir": requested_source_dir,
                "local_dir": str(local_dir),
                "recursive": recursive,
                "blockers": (
                    list(get_result.get("blockers") or ["remote_archive_download_failed"])
                    if get_result.get("status") != "completed"
                    else ["downloaded_archive_missing"]
                ),
                "artifacts": [],
                "list_result": list_result,
                "pack_result": pack_result,
                "get_result": get_result,
                "authorization": authorization,
                "remote_archive_path": remote_archive,
                "archive_path": str(archive),
            },
            status="BLOCK",
            side_effect_level="P3_remote_read",
        )
    artifacts = []
    manifest_path = local_dir / manifest_name
    try:
        if manifest_path.exists() or manifest_path.is_symlink():
            raise FileExistsError(f"cannot replace existing collection manifest: {manifest_path}")
        with tarfile.open(archive, "r:gz") as handle:
            safe_extract_tar(
                handle,
                local_dir,
                expected_paths=existing,
                expected_files_only=True,
                reserved_names=(archive.name, manifest_name),
            )
        for name in existing:
            path = local_dir / name
            artifacts.append(
                {
                    "name": Path(name).name,
                    "role": gaussian_artifact_role(Path(name).name),
                    "relative_source": str(Path(name).as_posix()),
                    "path": str(path),
                    "exists": path.exists(),
                    "sha256": file_sha256(path) if path.exists() and path.is_file() else None,
                }
            )
    except (OSError, ValueError, EOFError, tarfile.TarError) as exc:
        return gaussian_remote_boundary(
            {
                "backend": backend,
                "source_dir": source_dir,
                "requested_source_dir": requested_source_dir,
                "local_dir": str(local_dir),
                "recursive": recursive,
                "blockers": [
                    "local_destination_exists"
                    if isinstance(exc, FileExistsError)
                    else "archive_extraction_failed"
                ],
                "extraction_error": type(exc).__name__,
                "artifacts": [],
                "list_result": list_result,
                "pack_result": pack_result,
                "get_result": get_result,
                "authorization": authorization,
                "remote_archive_path": remote_archive,
                "archive_path": str(archive),
            },
            status="BLOCK",
            side_effect_level="P3_remote_read",
        )
    manifest = {
        "backend": backend,
        "source_dir": source_dir,
        "requested_source_dir": requested_source_dir,
        "local_dir": str(local_dir),
        "recursive": recursive,
        "artifacts": artifacts,
        "list_result": list_result,
        "pack_result": pack_result,
        "get_result": get_result,
        "authorization": authorization,
    }
    try:
        publish_new_bytes(manifest_path, json.dumps(manifest, indent=2).encode("utf-8"))
    except OSError as exc:
        return gaussian_remote_boundary(
            {
                **manifest,
                "artifacts": [],
                "blockers": [
                    "local_destination_exists"
                    if isinstance(exc, FileExistsError)
                    else "collection_manifest_publish_failed"
                ],
                "publication_error": type(exc).__name__,
            },
            status="BLOCK",
            side_effect_level="P3_remote_read",
        )
    return gaussian_remote_boundary(
        {**manifest, "manifest_path": str(manifest_path), "output_refs": [str(manifest_path)]},
        status="ok" if get_result.get("status") == "completed" else "BLOCK",
        side_effect_level="P3_remote_read",
    )


def vaspkit_vtst_profile(arguments: JsonDict | None = None) -> JsonDict:
    arguments = arguments or {}
    requested_target = optional_string(arguments.get("target"))
    effective_target = (
        resolve_remote_target(requested_target)
        if requested_target
        else REMOTE_DEFAULT_TARGET or None
    )
    wsl_registry = wsl_command_registry()
    audit_text = read_audit_text("cluster-yzw-audit.txt", max_chars=30000)
    vtst_tools = [
        "nebmake.pl",
        "nebef.pl",
        "nebbarrier.pl",
        "nebmovie.pl",
        "nebconverge.pl",
        "chgsum.pl",
    ]
    probe: JsonDict = {
        "requested": bool(arguments.get("probe_remote")),
        "status": "not_requested",
        "available": None,
        "path": None,
        "version": None,
    }
    if arguments.get("probe_remote"):
        probe_script = "\n".join(
            [
                "set +e",
                "module_status=not_available",
                "if command -v module >/dev/null 2>&1; then module load VASPKIT/1.4.0 >/dev/null 2>&1; module_status=$?; fi",
                "vaspkit_path=$(command -v vaspkit 2>/dev/null || true)",
                "vaspkit_version=",
                'if [ -n "$vaspkit_path" ]; then vaspkit_version=$(vaspkit -version 2>&1 | head -n 1); fi',
                'printf \'__CHEM_VASPKIT_PROBE__|module_status=%s|path=%s|version=%s\\n\' "$module_status" "$vaspkit_path" "$vaspkit_version"',
            ]
        )
        execution = run_remote_process(
            target=effective_target,
            remote_command="bash -lc " + quote_linux(probe_script),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="vaspkit-capability-probe",
            side_effect_level="P3_remote_probe",
        )
        marker = next(
            (
                line.strip()
                for line in str(execution.get("stdout") or "").splitlines()
                if line.startswith("__CHEM_VASPKIT_PROBE__|")
            ),
            None,
        )
        fields = {
            key: value
            for key, value in (
                item.split("=", 1) for item in (marker or "").split("|")[1:] if "=" in item
            )
        }
        path = optional_string(fields.get("path"))
        available = bool(path)
        probe = {
            "requested": True,
            "status": "available" if available else "unavailable",
            "available": available,
            "path": path,
            "version": optional_string(fields.get("version")),
            "module_status": fields.get("module_status"),
            "execution": execution,
        }
        if execution.get("status") != "completed":
            probe["status"] = "failed"
            probe["available"] = None
    audit_seen = "vaspkit" in audit_text
    seen = probe["available"] if probe["requested"] else (True if audit_seen else None)
    return {
        "status": "ok",
        "wsl": {
            "vaspkit": wsl_registry.get("vaspkit"),
            "ifermi": wsl_registry.get("ifermi"),
            "btp2": wsl_registry.get("btp2") or wsl_registry.get("boltztrap2"),
            "bader": wsl_registry.get("bader"),
        },
        "remote": {
            "target": effective_target,
            "vaspkit_seen": seen,
            "vaspkit_availability": probe["status"],
            "vaspkit_availability_source": "remote_probe"
            if probe["requested"]
            else "static_audit_or_unverified",
            "vaspkit_probe": probe,
            "vtst_tools_seen": [tool for tool in vtst_tools if tool in audit_text],
            "module_hints": ["VASPKIT/1.4.0", "vtstscripts/1029"],
        },
        "legacy_refs": [
            r"vasp_calculDFT\automation\services\remote_vaspkit_smoke_service.py",
            r"vasp_calculDFT\automation\services\remote_backend_capability_probe_service.py",
            r"vasp_calculDFT\automation\services\bader_charge_postprocess_service.py",
        ],
        "boundary": "VASPKIT/VTST postprocessing and setup outputs are local/remote tool results; they are not VASP completion, NEB scientific proof, or final claims",
    }


def vaspkit_run_task(arguments: JsonDict) -> JsonDict:
    task_lines = [str(line) for line in arguments["task_lines"]]
    if not task_lines:
        raise ValueError("task_lines must not be empty")
    return run_backend_command_with_input(
        backend=str(arguments["backend"]),
        executable="vaspkit",
        args=[],
        stdin_text="\n".join(task_lines) + "\n",
        workdir=optional_string(arguments.get("workdir")),
        target=optional_string(arguments.get("target")),
        timeout_seconds=int(arguments.get("timeout_seconds") or 600),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id="vaspkit",
    )


def vaspkit_run_command(arguments: JsonDict) -> JsonDict:
    stdin_lines = [str(line) for line in arguments.get("stdin_lines") or []]
    executable = str(arguments.get("executable") or "vaspkit")
    return run_backend_command_with_input(
        backend=str(arguments["backend"]),
        executable=executable,
        args=[str(arg) for arg in arguments.get("args") or []],
        stdin_text=("\n".join(stdin_lines) + "\n") if stdin_lines else None,
        workdir=optional_string(arguments.get("workdir")),
        target=optional_string(arguments.get("target")),
        timeout_seconds=int(arguments.get("timeout_seconds") or 600),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id=Path(executable).name,
    )


def vtst_run_script(arguments: JsonDict) -> JsonDict:
    script_name = str(arguments["script_name"])
    allowed = {
        "nebmake.pl",
        "nebef.pl",
        "nebbarrier.pl",
        "nebmovie.pl",
        "nebconverge.pl",
        "chgsum.pl",
        "vfin.pl",
    }
    if script_name not in allowed:
        raise ValueError(f"unsupported VTST script: {script_name}")
    return run_backend_command_with_input(
        backend=str(arguments["backend"]),
        executable=script_name,
        args=[str(arg) for arg in arguments.get("args") or []],
        stdin_text=None,
        workdir=optional_string(arguments.get("workdir")),
        target=optional_string(arguments.get("target")),
        timeout_seconds=int(arguments.get("timeout_seconds") or 600),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id=script_name,
    )


def vaspkit_generate_kpoints(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    mode = str(arguments["mode"]).lower().replace("_", "-")
    mesh = [int(value) for value in arguments.get("mesh") or [1, 1, 1]]
    line_path = [
        str(value)
        for value in arguments.get("line_path")
        or ["G 0 0 0", "X 0.5 0 0", "M 0.5 0.5 0", "G 0 0 0"]
    ]
    if mode in {"gamma", "gamma-only"}:
        content = "Gamma\n0\nGamma\n1 1 1\n0 0 0\n"
    elif mode in {"monkhorst", "monkhorst-pack", "mp"}:
        content = f"Monkhorst-Pack\n0\nMonkhorst-Pack\n{mesh[0]} {mesh[1]} {mesh[2]}\n0 0 0\n"
    elif mode in {"slab", "slab-2d", "2d"}:
        content = f"Slab 2D\n0\nGamma\n{mesh[0]} {mesh[1]} 1\n0 0 0\n"
    elif mode in {"line", "line-mode", "band"}:
        content = (
            "\n".join(["Line-mode band path", "20", "Line-mode", "reciprocal", *line_path]) + "\n"
        )
    else:
        raise ValueError(f"unsupported KPOINTS mode: {mode}")
    path = workdir / "KPOINTS"
    if bool(arguments.get("write")):
        workdir.mkdir(parents=True, exist_ok=True)
        write_text_lf(path, content)
    return {
        "status": "ok",
        "workdir": str(workdir),
        "mode": mode,
        "mesh": mesh,
        "path": str(path),
        "written": bool(arguments.get("write")),
        "content": content,
    }


def vaspkit_dos_postprocess(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    summary = parse_vaspkit_doscar(workdir / "DOSCAR")
    return {
        "status": "ok" if summary["exists"] else "missing_input",
        "workdir": str(workdir),
        "summary": summary,
        "planned_tools": ["vaspkit DOS menu"],
    }


def vaspkit_band_postprocess(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    summary = parse_vaspkit_eigenval(workdir / "EIGENVAL")
    procar_exists = (workdir / "PROCAR").exists()
    return {
        "status": "ok" if summary["exists"] else "missing_input",
        "workdir": str(workdir),
        "summary": summary,
        "procar_exists": procar_exists,
        "planned_tools": ["vaspkit band menu"],
    }


def vaspkit_neb_postprocess(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    neb = parse_vtst_neb(workdir)
    return {
        "status": "ok" if neb["image_count"] else "missing_input",
        **neb,
        "planned_tools": ["nebresults.pl", "nebbarrier.pl", "vaspkit NEB menu"],
    }


def vtst_neb_check(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    neb = parse_vtst_neb(workdir)
    blockers = []
    if neb["image_count"] < 3:
        blockers.append("neb_requires_at_least_three_images")
    for image in neb["images"]:
        if not image["has_poscar"]:
            blockers.append(f"image_{image['image']}_missing_poscar")
        if not image["has_outcar"]:
            blockers.append(f"image_{image['image']}_missing_outcar")
    return {
        "status": "ok" if not blockers else "needs_attention",
        "workdir": str(workdir),
        "blockers": blockers,
        "details": neb,
    }


def vtst_neb_summarize(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    neb = parse_vtst_neb(workdir)
    return {"status": "ok" if neb["barrier"] is not None else "missing_input", **neb}


def local_tool_registry() -> dict[str, JsonDict]:
    # A small known set plus explicit command overrides; audits are reference data only.
    registry: dict[str, JsonDict] = {}
    names = {
        "ssh",
        "scp",
        "sftp",
        "rsync",
        "git",
        "wsl",
        "vaspkit",
        "phonopy",
        "sumo-bandplot",
        "gmx",
        "formchk",
        "Multiwfn",
        "obabel",
    }
    names.update(
        key.removeprefix("CHEM_COMPUTE_COMMAND_").lower().replace("_", "-")
        for key in os.environ
        if key.startswith("CHEM_COMPUTE_COMMAND_")
    )
    for name in sorted(names):
        command = local_command_path(name)
        if not Path(command).is_file():
            continue
        registry[name.lower()] = {
            "name": name,
            "command": command,
            "source": "current-machine",
            "command_type": "executable",
            "env_id": "local",
            "side_effect_level": classify_tool_side_effect(name),
        }
    return registry


def python_env_registry() -> dict[str, JsonDict]:
    return {
        "main-python": {
            "python": sys.executable,
            "description": "Current Chem Compute project Python interpreter",
        },
        "system-python-3.12": {
            "python": str(B_DRIVE_MAIN_PYTHON),
            "description": "Configured local scientific Python interpreter",
        },
        "defects": {
            "python": str(B_DRIVE_DEFECTS_PYTHON),
            "description": "Defect workflow environment for pydefect/shakenbreak/vise wrappers",
        },
        "md-post": {
            "python": str(B_DRIVE_MD_POST_PYTHON),
            "description": "MD post-processing Python environment",
        },
        "pyprocar": {
            "python": str(B_DRIVE_PYPROCAR_PYTHON),
            "description": "Electronic post-processing environment for PyProcar/PyVista/VTK",
        },
    }


def read_audit_text(filename: str, *, max_chars: int) -> str:
    path = DEFAULT_AUDIT_ROOT / filename
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[:max_chars]


def wsl_executable() -> str:
    return local_command_path("wsl")


def wsl_command_registry() -> dict[str, JsonDict]:
    if not Path(wsl_executable()).is_file():
        return {}
    return {
        name: {
            "name": name,
            "command": name,
            "source": "wsl-path",
            "env_id": "wsl",
            "found": None,
            "availability": "not_probed",
            "side_effect_level": classify_tool_side_effect(name),
        }
        for name in ("bash", "python3", "vaspkit", "phonopy", "gmx", "lmp", "bader", "critic2")
    }


def wsl_command_line(*, executable: str, args: list[str], workdir: str | None) -> list[str]:
    command = [wsl_executable(), "--exec"]
    if workdir:
        shell_command = (
            "cd " + quote_linux(workdir) + " && " + quote_linux_args([executable, *args])
        )
        return [*command, "bash", "-lc", shell_command]
    return [*command, executable, *args]


def local_command_path(tool_id: str) -> str:
    return resolve_local_command(tool_id)


def quote_linux(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def quote_linux_args(values: list[str]) -> str:
    return " ".join(quote_linux(value) for value in values)


def run_remote_process(
    *,
    target: str | None,
    remote_command: str,
    timeout_seconds: int,
    expected_outputs: list[str],
    tool_id: str,
    side_effect_level: str,
    stdin_text: str | None = None,
    observed_at: datetime | None = None,
) -> JsonDict:
    ssh_target = normalize_remote_target(target)
    result = run_process(
        command=[local_command_path("ssh"), ssh_target, remote_command],
        workdir=str(PROJECT_ROOT),
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_outputs,
        tool_id=tool_id,
        env_id=f"remote:{ssh_target}",
        side_effect_level=side_effect_level,
        stdin_text=stdin_text,
        qualification_boundary="remote command result only; not product authorization or final scientific success",
    )
    client_workdir = str(result.pop("workdir", PROJECT_ROOT))
    return project_transport_receipt(
        result,
        operation=TransportOperation.PROCESS,
        execution_location=TransportExecutionLocation.REMOTE_TARGET,
        transport=TransportKind.SSH_COMMAND,
        target=ssh_target,
        client_workdir=client_workdir,
        observed_at=observed_at,
    )


def resolve_remote_shell_path(
    target: str | None, path: str, *, timeout_seconds: int = 120
) -> JsonDict:
    script = "\n".join(
        [
            f"path={quote_linux(path)}",
            'path="${path/#\\$HOME/$HOME}"',
            'path="${path/#\\~/$HOME}"',
            'path="${path//\\$USER/$USER}"',
            'printf "%s\\n" "$path"',
        ]
    )
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(script),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="remote-resolve-shell-path",
        side_effect_level="P0_readonly",
    )
    lines = [line.strip() for line in str(result.get("stdout") or "").splitlines() if line.strip()]
    return {**result, "path": lines[-1] if lines else None}


def local_checksum(*, path: Path, algorithm: str) -> JsonDict:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return {
        "status": "ok",
        "location": "local",
        "path": str(path),
        "algorithm": algorithm,
        "hexdigest": digest.hexdigest(),
        "size": path.stat().st_size,
        "qualification_boundary": "checksum verifies bytes only; not artifact promotion or scientific success",
        "can_promote_to_success": False,
    }


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _project_facade_readback_file_facts(path: Path) -> tuple[int, str]:
    """Hash one regular file and refuse replacement or mutation during readback."""

    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("collection readback requires a regular file")
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        opened_before = os.fstat(handle.fileno())
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
        opened_after = os.fstat(handle.fileno())
    after = path.lstat()
    identities = (
        "st_dev",
        "st_ino",
        "st_mode",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
    )
    if (
        not stat.S_ISREG(before.st_mode)
        or not stat.S_ISREG(opened_before.st_mode)
        or any(getattr(before, key) != getattr(opened_before, key) for key in identities)
        or not stat.S_ISREG(opened_after.st_mode)
        or not stat.S_ISREG(after.st_mode)
        or any(getattr(opened_before, key) != getattr(opened_after, key) for key in identities)
        or any(getattr(opened_after, key) != getattr(after, key) for key in identities)
    ):
        raise ValueError("collection file changed during readback")
    return opened_after.st_size, digest.hexdigest()


def safe_extract_tar(
    archive: tarfile.TarFile,
    destination: Path,
    *,
    expected_paths: Iterable[str] | None = None,
    expected_files_only: bool = False,
    reserved_names: tuple[str, ...] = (),
) -> None:
    """Check the entire namespace, then stream files into exclusive new names."""
    destination = destination.resolve()
    members: dict[PurePosixPath, tarfile.TarInfo] = {}
    directories: set[PurePosixPath] = set()

    def relative_path(name: str) -> PurePosixPath:
        path = PurePosixPath(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or "\\" in name
            or ":" in name
            or any(character in name for character in "\r\n\0")
        ):
            raise ValueError(f"unsafe tar member path: {name}")
        return path

    reserved = {relative_path(name) for name in reserved_names}
    for member in archive.getmembers():
        path = relative_path(member.name)
        tarfile.data_filter(member, str(destination))
        if not member.isfile() and not member.isdir():
            raise tarfile.FilterError(
                f"archive links and special files are forbidden: {member.name}"
            )
        if not path.parts:
            if member.isdir():
                continue
            raise ValueError("archive file name is empty")
        if path in members or path in reserved:
            raise ValueError(f"duplicate or reserved tar member path: {member.name}")
        members[path] = member
        directories.update(parent for parent in path.parents if parent.parts)
        if member.isdir():
            directories.add(path)
    if any(path in members and not members[path].isdir() for path in directories):
        raise ValueError("archive file conflicts with a directory path")
    if directories & reserved:
        raise ValueError("archive directory conflicts with a reserved output path")
    if expected_paths is not None:
        expected = {relative_path(name) for name in expected_paths}
        if not expected or any(not path.parts for path in expected):
            raise ValueError("archive requires nonempty expected output paths")
        namespace = set(members) | directories
        if not expected.issubset(namespace):
            raise ValueError("archive is missing listed output paths")
        if expected_files_only and any(
            path not in members or not members[path].isfile() for path in expected
        ):
            raise ValueError("archive listed outputs must be regular files")
        if any(
            not any(
                path.is_relative_to(root) or (path in directories and root.is_relative_to(path))
                for root in expected
            )
            for path in members
        ):
            raise ValueError("archive contains unlisted output paths")
    # Reject every known conflict before the first directory or file is created.
    for path, member in members.items():
        target = destination.joinpath(*path.parts)
        assert_no_reparse_path(destination, target)
        if target.exists() and (not member.isdir() or not target.is_dir()):
            raise FileExistsError(f"cannot replace existing archive destination: {target}")
    for path in directories:
        target = destination.joinpath(*path.parts)
        assert_no_reparse_path(destination, target)
        if target.exists() and not target.is_dir():
            raise FileExistsError(f"archive parent is not a directory: {target}")
    destination.mkdir(parents=True, exist_ok=True)
    for path in sorted(directories, key=lambda value: (len(value.parts), value.parts)):
        target = destination.joinpath(*path.parts)
        assert_no_reparse_path(destination, target)
        target.mkdir(exist_ok=True)
    for path, member in members.items():
        if member.isdir():
            continue
        target = destination.joinpath(*path.parts)
        assert_no_reparse_path(destination, target)
        reader = archive.extractfile(member)
        if reader is None:
            raise ValueError(f"archive file data is missing: {member.name}")
        with reader, target.open("xb") as writer:
            shutil.copyfileobj(reader, writer, length=1024 * 1024)


def is_dangerous_remote_command(command: str) -> bool:
    lowered = command.lower()
    forbidden = [
        "rm -rf",
        "scancel",
        "qdel",
        "pkill",
        "killall",
        "shutdown",
        "reboot",
        "mkfs",
        "dd ",
    ]
    return any(token in lowered for token in forbidden)


def parse_vaspkit_doscar(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "path": str(path), "point_count": 0, "fermi_energy": None}
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    header_values = parse_float_values(lines[5]) if len(lines) > 5 else []
    point_count = int(header_values[2]) if len(header_values) >= 3 else max(0, len(lines) - 6)
    fermi = header_values[3] if len(header_values) >= 4 else None
    numeric_rows = [line for line in lines[6:] if len(parse_float_values(line)) >= 2]
    return {
        "exists": True,
        "path": str(path),
        "point_count": min(point_count, len(numeric_rows)) if point_count else len(numeric_rows),
        "fermi_energy": fermi,
    }


def parse_vaspkit_eigenval(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "path": str(path), "band_gap": None}
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    rows = [values for line in lines[6:] if len(values := parse_float_values(line)) >= 3]
    occupied = [values[1] for values in rows if values[-1] > 0.5]
    unoccupied = [values[1] for values in rows if values[-1] <= 0.5]
    band_gap = min(unoccupied) - max(occupied) if occupied and unoccupied else None
    return {"exists": True, "path": str(path), "row_count": len(rows), "band_gap": band_gap}


def parse_vtst_neb(workdir: Path) -> JsonDict:
    image_dirs = sorted(
        path for path in workdir.iterdir() if path.is_dir() and re.fullmatch(r"\d{2}", path.name)
    )
    neb_path = workdir / "neb.dat"
    if not neb_path.exists():
        neb_path = workdir / "NEB.dat"
    neb_points = []
    if neb_path.exists():
        for line in neb_path.read_text(encoding="utf-8", errors="replace").splitlines():
            values = parse_float_values(line)
            if len(values) >= 2:
                neb_points.append({"reaction_coordinate": values[0], "energy": values[1]})
    energies = [point["energy"] for point in neb_points]
    barrier = max(energies) - energies[0] if energies else None
    images = []
    for image_dir in image_dirs:
        force = None
        outcar = image_dir / "OUTCAR"
        if outcar.exists():
            force = parse_max_force_from_text(outcar.read_text(encoding="utf-8", errors="replace"))
        images.append(
            {
                "image": image_dir.name,
                "has_poscar": (image_dir / "POSCAR").exists(),
                "has_oszicar": (image_dir / "OSZICAR").exists(),
                "has_outcar": outcar.exists(),
                "max_force": force,
            }
        )
    return {
        "workdir": str(workdir),
        "image_count": len(image_dirs),
        "images": images,
        "neb_dat": {"path": str(neb_path), "exists": neb_path.exists(), "points": neb_points},
        "barrier": barrier,
    }


def parse_max_force_from_text(text: str) -> float | None:
    max_force = None
    for line in text.splitlines():
        values = parse_float_values(line)
        if len(values) >= 6:
            fx, fy, fz = values[-3:]
            norm = (fx * fx + fy * fy + fz * fz) ** 0.5
            max_force = norm if max_force is None else max(max_force, norm)
    return max_force


def parse_float_values(text: str) -> list[float]:
    return [
        float(match) for match in re.findall(r"[+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?", text)
    ]


def run_backend_command_with_input(
    *,
    backend: str,
    executable: str,
    args: list[str],
    stdin_text: str | None,
    workdir: str | None,
    target: str | None,
    timeout_seconds: int,
    expected_outputs: list[str],
    tool_id: str,
) -> JsonDict:
    normalized = backend.lower()
    if normalized == "wsl":
        command = wsl_command_line(executable=executable, args=args, workdir=workdir)
        return run_process(
            command=command,
            workdir=str(PROJECT_ROOT),
            timeout_seconds=timeout_seconds,
            expected_outputs=expected_outputs,
            tool_id=tool_id,
            env_id="wsl",
            side_effect_level=classify_tool_side_effect(tool_id),
            stdin_text=stdin_text,
            qualification_boundary="VASPKIT/VTST WSL result only; not VASP completion, NEB proof, or final scientific success",
        )
    if normalized == "remote":
        lines = ["set -e"]
        if workdir:
            lines.append(f"cd {quote_linux(workdir)}")
        lines.append(quote_linux_args([executable, *args]))
        remote_command = "bash -lc " + quote_linux("\n".join(lines))
        return run_remote_process(
            target=target,
            remote_command=remote_command,
            timeout_seconds=timeout_seconds,
            expected_outputs=expected_outputs,
            tool_id=tool_id,
            side_effect_level=classify_tool_side_effect(tool_id),
            stdin_text=stdin_text,
        )
    if normalized == "local-wrapper":
        registry = local_tool_registry()
        wrapper_id = Path(executable).stem.lower()
        command_path = str(registry.get(wrapper_id, {}).get("command") or executable)
        return run_process(
            command=[command_path, *args],
            workdir=workdir,
            timeout_seconds=timeout_seconds,
            expected_outputs=expected_outputs,
            tool_id=tool_id,
            env_id="local-wrapper",
            side_effect_level=classify_tool_side_effect(tool_id),
            stdin_text=stdin_text,
            qualification_boundary="local wrapper VASPKIT/VTST result only; not final scientific success",
        )
    raise ValueError("backend must be one of: wsl, remote, local-wrapper")


def run_process(
    *,
    command: list[str],
    workdir: str | None,
    timeout_seconds: int,
    expected_outputs: list[str],
    tool_id: str,
    env_id: str,
    side_effect_level: str,
    stdin_text: str | None = None,
    qualification_boundary: str = "local tool execution result only; not final scientific success",
) -> JsonDict:
    if not workdir:
        raise ValueError(
            "workdir is required; refusing to execute with an implicit project-root cwd"
        )
    cwd = Path(workdir)
    if not cwd.is_absolute():
        raise ValueError("workdir must be an absolute path")
    if not cwd.exists() or not cwd.is_dir():
        raise ValueError(f"workdir must be an existing directory: {cwd}")
    started = time.time()
    run_kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "text": True,
        "capture_output": True,
        "timeout": timeout_seconds,
        "check": False,
    }
    if stdin_text is None:
        run_kwargs["stdin"] = subprocess.DEVNULL
    else:
        run_kwargs["input"] = stdin_text
    completed = subprocess.run(command, **run_kwargs)
    artifacts = []
    for output in expected_outputs:
        path = Path(output)
        if not path.is_absolute():
            path = cwd / path
        artifacts.append(
            {
                "path": str(path),
                "exists": path.exists(),
                "size": path.stat().st_size if path.exists() and path.is_file() else None,
            }
        )
    return {
        "status": "completed" if completed.returncode == 0 else "failed",
        "tool_id": tool_id,
        "env_id": env_id,
        "workdir": str(cwd),
        "command_preview": command,
        "side_effect_level": side_effect_level,
        "authorization_ref": None,
        "exit_code": completed.returncode,
        "stdout": completed.stdout[-20000:],
        "stderr": completed.stderr[-20000:],
        "duration_seconds": round(time.time() - started, 3),
        "artifacts": artifacts,
        "qualification_boundary": qualification_boundary,
        "can_promote_to_success": False,
    }


def iter_text_files(root: Path) -> Iterable[Path]:
    for path in root.rglob("*"):
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            yield path


def first_existing_path(paths: Iterable[Path]) -> Path:
    for path in paths:
        if path.exists():
            return path
    rendered = ", ".join(str(path) for path in paths)
    raise FileNotFoundError(f"none of the expected runtime files exist: {rendered}")


def flatten_yaml_items(value: Any) -> Iterable[JsonDict]:
    if isinstance(value, dict):
        if any(str(key).endswith("id") or str(key) == "anchor_id" for key in value):
            yield value
        for child in value.values():
            yield from flatten_yaml_items(child)
    elif isinstance(value, list):
        for child in value:
            yield from flatten_yaml_items(child)


def bounded_path(root: Path, raw_path: str) -> Path:
    root_resolved = root.resolve()
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = root / raw_path
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"path is outside allowed root: {raw_path}") from exc
    if not resolved.exists():
        raise FileNotFoundError(str(resolved))
    return resolved


def resolve_under_any_root(raw_path: str, roots: list[Path]) -> Path:
    candidate = Path(raw_path)
    if candidate.is_absolute() and candidate.exists():
        resolved = candidate.resolve()
        for root in roots:
            try:
                resolved.relative_to(root.resolve())
                return resolved
            except ValueError:
                continue
    for root in roots:
        try:
            return bounded_path(root, raw_path)
        except (FileNotFoundError, ValueError):
            continue
    raise FileNotFoundError(raw_path)


def read_text_window(*, path: Path, start_line: int, max_lines: int, max_chars: int) -> JsonDict:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    start_index = max(0, start_line - 1)
    selected = lines[start_index : start_index + max_lines]
    content = "\n".join(selected)
    if len(content) > max_chars:
        content = content[: max_chars - 20] + "\n...[truncated]"
    return {
        "status": "ok",
        "path": str(path),
        "start_line": start_index + 1,
        "end_line": start_index + len(selected),
        "total_lines": len(lines),
        "content": content,
    }


def optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def normalize_remote_target(target: str | None) -> str:
    return resolve_remote_target(target)


def compact_text(text: str, max_chars: int = 500) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 3] + "..."


def infer_env_for_wrapper(tool_id: str) -> str:
    if tool_id.startswith("wsl-") or tool_id.startswith("sxdefectalign"):
        return "wsl"
    if tool_id in {"pydefect", "pydefect-vasp", "shakenbreak", "vise", "defects-python"}:
        return "defects"
    return "windows"


def classify_tool_side_effect(tool_id: str) -> str:
    lower = tool_id.lower()
    if lower in {"git", "uv", "python", "pip", "node", "npm", "pnpm", "npx"}:
        return "P1_local_process"
    if lower in {"7z", "pdflatex", "xelatex", "lualatex", "latex", "bibtex", "biber"}:
        return "P2_local_file_write"
    if lower in {"rclone", "rsync", "scp", "sftp", "ssh"}:
        return "P3_transfer_or_remote"
    return "P2_local_science_tool"


if __name__ == "__main__":
    raise SystemExit(main())
