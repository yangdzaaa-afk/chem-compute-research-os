"""MCP schema, compatibility aliases and SDK tool projections."""
from __future__ import annotations

import json
from typing import Any

import jsonschema
from chem_compute_core.collection_source_attestation import RemoteCollectionSourceAttestationV1
from chem_compute_core.execution_lifecycle import ExecutionActionKind
from chem_compute_core.execution_mode import (
    ExecutionMode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_mcp_shared import JsonDict, ToolSpec
from execution_authority import DECISION_CONTEXT_FIELDS, execution_authority_required
from mcp_profiles import _DIRECT_SLURM_SUBMIT_TOOLS as _DIRECT_SLURM_SUBMIT_TOOLS
from mcp_profiles import MCP_DISCOVERY_DETAILS as MCP_DISCOVERY_DETAILS
from mcp_profiles import MCP_DISCOVERY_STAGE_TOOLS as MCP_DISCOVERY_STAGE_TOOLS
from mcp_profiles import (
    MCP_DISCOVERY_SUMMARY_MAX_ENUM_VALUES as MCP_DISCOVERY_SUMMARY_MAX_ENUM_VALUES,
)
from mcp_profiles import (
    MCP_DISCOVERY_SUMMARY_MAX_PROPERTIES as MCP_DISCOVERY_SUMMARY_MAX_PROPERTIES,
)
from mcp_profiles import PROJECT_FACADE_CONTRACT_VERSION as PROJECT_FACADE_CONTRACT_VERSION
from mcp_profiles import compute_tool_profile as compute_tool_profile
from project_background import submission_monitor_options_schema

from mcp import types as mcp_types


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
    if tool.name in _DIRECT_SLURM_SUBMIT_TOOLS:
        properties = schema.setdefault("properties", {})
        properties.update(
            {
                "project_root": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Local project identity used to scope monitor evidence for this exact submission.",
                },
                "background_monitor": {
                    "type": "boolean",
                    "default": True,
                    "description": "Register a read-only terminal-state monitor for the exact Slurm job IDs returned by this submission.",
                },
                "monitor_max_seconds": {
                    "type": "integer",
                    "minimum": 60,
                    "maximum": 604800,
                    "default": 86400,
                },
                "monitor_poll_seconds": {
                    "type": "integer",
                    "minimum": 15,
                    "maximum": 3600,
                    "default": 180,
                },
                "monitor_options": submission_monitor_options_schema(),
            }
        )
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


def _mcp_discovery_schema_summary(schema: object, *, depth: int = 0) -> JsonDict:
    """Return the small, guidance-only part of a JSON schema.

    ``chem_compute_list_tools`` is a router tool, so its result is placed in the
    model context as ordinary tool output.  Full Pydantic schemas for VASP and
    ML tools can be hundreds of kilobytes; the daily discovery path only needs
    names and required fields to choose a next tool.  A caller can request the
    authoritative schema with ``detail=full``.
    """

    if not isinstance(schema, dict):
        return {}
    summary: JsonDict = {}
    for key in (
        "type",
        "const",
        "default",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "format",
        "$ref",
    ):
        if key in schema:
            summary[key] = schema[key]
    for key in ("enum", "anyOf", "oneOf"):
        value = schema.get(key)
        if not isinstance(value, list):
            continue
        if key == "enum":
            summary[key] = value[:MCP_DISCOVERY_SUMMARY_MAX_ENUM_VALUES]
            if len(value) > MCP_DISCOVERY_SUMMARY_MAX_ENUM_VALUES:
                summary[f"{key}_truncated"] = True
        elif depth == 0:
            summary[key] = [
                _mcp_discovery_schema_summary(item, depth=depth + 1) for item in value[:8]
            ]
            if len(value) > 8:
                summary[f"{key}_truncated"] = True
    required = schema.get("required")
    if isinstance(required, list) and required:
        summary["required"] = [str(item) for item in required]
    properties = schema.get("properties")
    if isinstance(properties, dict):
        names = [str(name) for name in properties]
        if depth >= 1:
            summary["property_names"] = names[:MCP_DISCOVERY_SUMMARY_MAX_PROPERTIES]
            summary["property_count"] = len(names)
        else:
            # The all-tools response only needs a field inventory.  Returning
            # per-field bounds and nested models here recreates the large
            # schema payload this summary mode is intended to avoid.
            summary["field_names"] = names[:MCP_DISCOVERY_SUMMARY_MAX_PROPERTIES]
            summary["field_count"] = len(names)
            if len(names) > MCP_DISCOVERY_SUMMARY_MAX_PROPERTIES:
                summary["field_names_truncated"] = True
    items = schema.get("items")
    if isinstance(items, dict):
        summary["items"] = _mcp_discovery_schema_summary(items, depth=depth + 1)
    additional = schema.get("additionalProperties")
    if isinstance(additional, bool):
        summary["additionalProperties"] = additional
    return summary


def _mcp_discovery_detail(arguments: JsonDict) -> str:
    raw_detail = arguments.get("detail")
    if raw_detail is None or str(raw_detail).strip() == "":
        if arguments.get("stage"):
            return "index"
        # The daily profile is the normal Codex installation profile.  Keep
        # full output as the backwards-compatible default for direct callers
        # and non-daily installations.
        return "summary" if compute_tool_profile() == "daily" else "full"
    detail = str(raw_detail).strip().lower()
    if detail not in MCP_DISCOVERY_DETAILS:
        allowed = ", ".join(MCP_DISCOVERY_DETAILS)
        raise ValueError(f"detail must be one of: {allowed}")
    return detail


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
    server: str,
    tool: ToolSpec,
    *,
    mode: ExecutionMode | str | None = None,
    detail: str = "full",
) -> JsonDict:
    if detail in {"index", "summary"}:
        description = tool.description
        if len(description) > 160:
            description = description[:157].rsplit(" ", 1)[0] + "..."
        if detail == "index":
            return {"name": tool.name, "description": description}
    input_schema = mcp_tool_input_schema(
        server, tool, mode=configured_execution_mode() if mode is None else mode
    )
    if detail == "summary":
        return {
            "name": tool.name,
            "description": description,
            "schema_detail": "summary",
            "input_schema_summary": _mcp_discovery_schema_summary(input_schema),
            "output_schema_available": tool.output_schema is not None,
        }
    return {
        "name": tool.name,
        "canonical_name": tool.name,
        "description": tool.description,
        "schema_detail": "full",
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
            "background_monitor": {"type": "object"},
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
            "requested_tool": {"type": ["string", "null"]},
            "tool_count": {"type": "integer", "minimum": 0},
            "available_tool_count": {"type": "integer", "minimum": 0},
            "tools": {"type": "array", "items": {"type": "object"}},
            "execution_mode": {"type": ["string", "null"]},
            "detail": {"type": ["string", "null"], "enum": [*MCP_DISCOVERY_DETAILS, None]},
            "stage": {"type": ["string", "null"], "enum": [*MCP_DISCOVERY_STAGE_TOOLS, None]},
            "schema_version": {"type": "string"},
            "not_modified": {"type": "boolean"},
            "call_with": {"type": "string", "enum": ["direct", "chem_compute_call_tool"]},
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


def project_facade_output_schema(*, compact_submit: bool = False) -> JsonDict:
    """Describe the stable user-facing fields shared by project facades."""

    schema = passthrough_object_schema(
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
            "observed_at": {"type": "string", "format": "date-time"},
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
    if compact_submit:
        schema["properties"].update(
            job_id={"type": "string", "minLength": 1},
            background_monitor={"type": ["object", "null"]},
            result_summary={"type": "object"},
        )
        schema["anyOf"] = [
            {"required": schema["required"]},
            {"required": ["task_id", "job_id"]},
            {
                "required": ["task_id", "result_summary"],
                "properties": {"status": {"enum": ["ok", "completed"]}},
            },
        ]
        schema["required"] = ["status"]
    return schema


def object_schema(properties: JsonDict, required: list[str] | None = None) -> JsonDict:
    return {
        "type": "object",
        "properties": properties,
        "required": required or [],
        "additionalProperties": False,
    }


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
