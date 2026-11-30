"""MCP SDK request context thread binding and protocol composition."""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import anyio
from chem_mcp_shared import JsonDict, ToolSpec
from mcp.server import Server
from mcp_discovery import normalize_compute_server_name as normalize_compute_server_name
from mcp_identity import runtime_server_version as runtime_server_version
from mcp_invocation import invoke_mcp_tool as invoke_mcp_tool
from mcp_operation_values import optional_string as optional_string
from mcp_profiles import _DIRECT_SLURM_SUBMIT_TOOLS as _DIRECT_SLURM_SUBMIT_TOOLS
from mcp_profiles import _REQUEST_CONTEXT_BINDING_TOOLS as _REQUEST_CONTEXT_BINDING_TOOLS
from mcp_profiles import SERVER_CHOICES as SERVER_CHOICES
from mcp_protocol import run_sdk_mcp_server as serve_sdk_mcp
from mcp_results import canonical_mcp_error as canonical_mcp_error
from mcp_results import mcp_error_call_result as mcp_error_call_result
from mcp_results import mcp_success_call_result as mcp_success_call_result
from mcp_schemas import normalize_tool_call_name as normalize_tool_call_name
from mcp_tool_registry import build_tools
from project_background import sdk_monitor_thread_binding

from mcp import types as mcp_types

_THREAD_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")


_REQUEST_THREAD_ID_KEYS = ("threadId", "codex_thread_id", "thread_id")


def _metadata_mapping(value: object) -> Mapping[str, object]:
    """Return request metadata without relying on a particular MCP model version."""
    if isinstance(value, Mapping):
        return value
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        for kwargs in ({"by_alias": True}, {}):
            try:
                dumped = model_dump(**kwargs)
            except TypeError:
                continue
            if isinstance(dumped, Mapping):
                return dumped
    return {}


def _request_context_thread_identifiers(app: Server) -> list[tuple[str, object]]:
    """Read every host-provided thread identifier without collapsing aliases."""
    try:
        context = app.request_context
    except (LookupError, RuntimeError):
        return []
    identifiers: list[tuple[str, object]] = []
    # MCP SDK versions expose the host metadata in slightly different places:
    # the current RequestContext.meta field, the request/params _meta alias,
    # or host adapters that attach the resolved thread directly to the context.
    # Flatten only the metadata aliases; never infer identity from request_id
    # or the transport session, which are not Codex chat identifiers.
    candidates = (
        getattr(context, "meta", None),
        getattr(context, "_meta", None),
        getattr(getattr(context, "request", None), "meta", None),
        getattr(getattr(context, "request", None), "_meta", None),
        getattr(getattr(getattr(context, "request", None), "params", None), "meta", None),
        getattr(getattr(getattr(context, "request", None), "params", None), "_meta", None),
        {
            key: getattr(context, key, None)
            for key in _REQUEST_THREAD_ID_KEYS
            if getattr(context, key, None) is not None
        },
    )

    def collect(value: object) -> None:
        mapping = _metadata_mapping(value)
        for key, item in mapping.items():
            if key in {"_meta", "meta"}:
                collect(item)
            elif key in _REQUEST_THREAD_ID_KEYS:
                identifiers.append((str(key), item))

    for candidate in candidates:
        collect(candidate)
    return identifiers


def _validated_thread_id(value: object, *, source: str) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str) or not _THREAD_ID_PATTERN.fullmatch(value.strip()):
        raise ValueError(f"{source}_thread_id_invalid")
    return value.strip()


def _sdk_request_thread_binding(
    app: Server,
    canonical_tool: str,
    arguments: Mapping[str, object],
) -> tuple[str | None, JsonDict | None]:
    """Resolve a wakeup target from this request, never from shared process state."""
    if (
        canonical_tool not in _REQUEST_CONTEXT_BINDING_TOOLS | _DIRECT_SLURM_SUBMIT_TOOLS
        and canonical_tool not in {"chem_compute_project_prepare", "chem_compute_research_orchestrate"}
    ):
        return None, None
    identifiers = _request_context_thread_identifiers(app)
    host_thread_id = None
    host_identifier_keys: set[str] = set()
    for key, raw_value in identifiers:
        candidate = _validated_thread_id(raw_value, source="request_context")
        if candidate is None:
            continue
        host_identifier_keys.add(key)
        if host_thread_id is not None and candidate != host_thread_id:
            return None, {
                "code": "request_context_thread_id_conflict",
                "message": "The MCP request metadata contains conflicting Codex thread identifiers.",
                "details": {"keys": sorted(host_identifier_keys)},
            }
        host_thread_id = candidate

    explicit_present = "codex_thread_id" in arguments
    explicit_thread_id = _validated_thread_id(
        arguments.get("codex_thread_id"), source="argument"
    ) if explicit_present else None
    if explicit_thread_id and host_thread_id and explicit_thread_id != host_thread_id:
        return None, {
            "code": "request_context_thread_id_conflict",
            "message": "codex_thread_id conflicts with the host-provided MCP request session identifier.",
            "details": {"argument_thread_id": explicit_thread_id, "request_context_thread_id": host_thread_id},
        }
    if host_thread_id:
        return host_thread_id, None
    # A tool argument is not evidence of the current SDK session. Keep the
    # submission path alive, but force monitor registration to report an
    # unbound session instead of targeting an arbitrary thread.
    # An explicit empty value prevents project_background's legacy environment
    # fallback. Slurm registration will then return a binding failure.
    return "", None


def _register_direct_slurm_submit_monitor(
    arguments: Mapping[str, object], payload: JsonDict, *, codex_thread_id: str | None
) -> None:
    """Attach follow-up to a direct domain submit using only returned IDs."""
    monitor_requested = arguments.get("background_monitor", True)
    if type(monitor_requested) is not bool:
        payload["background_monitor"] = {
            "status": "failed",
            "reason": "background_monitor_invalid",
            "submission_preserved": True,
        }
        return
    if not monitor_requested:
        payload["background_monitor"] = {
            "status": "skipped",
            "reason": "background_monitor_disabled",
            "submission_preserved": True,
        }
        return
    project_root = optional_string(arguments.get("project_root"))
    if not project_root:
        payload["background_monitor"] = {
            "status": "failed",
            "reason": "project_root_required_for_background_monitor",
            "submission_preserved": True,
        }
        return

    ids: list[str] = []

    def collect(value: object) -> None:
        if isinstance(value, Mapping):
            for key in ("job_ids",):
                raw = value.get(key)
                if isinstance(raw, (list, tuple)):
                    for item in raw:
                        if isinstance(item, (str, int)) and str(item).strip():
                            ids.append(str(item).strip())
            for key in ("job_id", "scheduler_job_id"):
                item = value.get(key)
                if isinstance(item, (str, int)) and str(item).strip():
                    ids.append(str(item).strip())
            for key in ("result", "submission", "submissions", "tasks"):
                collect(value.get(key))
        elif isinstance(value, (list, tuple)):
            for item in value:
                collect(item)

    collect(payload)
    job_ids = list(dict.fromkeys(ids))
    if not job_ids:
        return
    submitted = {
        "scheduler": "slurm",
        "submission_performed": True,
        "job_ids": job_ids,
        "job_id": job_ids[0],
        "task_record_path": payload.get("task_record_path"),
        "task_record_paths": payload.get("task_record_paths"),
        "task_record_ref": payload.get("task_record_ref"),
        "task_record_refs": payload.get("task_record_refs"),
    }
    from project_background import register_submission_monitor

    monitor_arguments = {
        **dict(arguments),
        "project_root": project_root,
        "execute": True,
        "backend": arguments.get("backend", "remote"),
        "target": arguments.get("target"),
        "codex_thread_id": codex_thread_id or "",
    }
    payload["background_monitor"] = register_submission_monitor(monitor_arguments, submitted)


async def _handle_sdk_call_tool(
    app: Server,
    server: str,
    tools: dict[str, ToolSpec],
    name: str,
    arguments: dict[str, Any] | None,
) -> mcp_types.CallToolResult | JsonDict:
    call_arguments = dict(arguments or {})
    execution_binding = call_arguments.pop("execution_binding", None)
    execution_mode = call_arguments.pop("execution_mode", None)
    canonical_tool = normalize_tool_call_name(server, name, tools)
    binding_tool = canonical_tool
    binding_arguments: Mapping[str, object] = call_arguments
    nested_arguments: dict[str, object] | None = None
    if canonical_tool == "chem_compute_call_tool" and server == "compute":
        nested_server = normalize_compute_server_name(call_arguments.get("server"))
        nested_name = str(call_arguments.get("tool") or "").strip()
        nested_tools = build_tools(nested_server) if nested_server in SERVER_CHOICES else {}
        binding_tool = normalize_tool_call_name(nested_server, nested_name, nested_tools)
        raw_nested_arguments = call_arguments.get("arguments")
        if isinstance(raw_nested_arguments, dict):
            nested_arguments = dict(raw_nested_arguments)
            binding_arguments = nested_arguments
    try:
        thread_id, binding_error = _sdk_request_thread_binding(
            app, binding_tool, binding_arguments
        )
    except ValueError as exc:
        return mcp_error_call_result(
            {
                "requested_tool": name,
                "canonical_tool": canonical_tool,
                "compatibility_alias_used": name != canonical_tool,
                "handler_executed": False,
                "call_status": "error",
                "result_status": "failed",
                "payload": None,
                "error": canonical_mcp_error(
                    code=str(exc),
                    message="The host-provided MCP request session identifier is invalid.",
                ),
            }
        )
    if binding_error is not None:
        return mcp_error_call_result(
            {
                "requested_tool": name,
                "canonical_tool": canonical_tool,
                "compatibility_alias_used": name != canonical_tool,
                "handler_executed": False,
                "call_status": "error",
                "result_status": "failed",
                "payload": None,
                "error": canonical_mcp_error(
                    code=str(binding_error["code"]),
                    message=str(binding_error["message"]),
                    details=binding_error.get("details"),
                ),
            }
        )
    if canonical_tool in _REQUEST_CONTEXT_BINDING_TOOLS and not (
        canonical_tool == "chem_compute_background_monitor" and call_arguments.get("action") != "start"
    ):
        call_arguments["codex_thread_id"] = thread_id
    elif nested_arguments is not None and binding_tool in _REQUEST_CONTEXT_BINDING_TOOLS:
        nested_arguments["codex_thread_id"] = thread_id
        call_arguments["arguments"] = nested_arguments

    def invoke() -> JsonDict:
        with sdk_monitor_thread_binding(thread_id or None):
            return invoke_mcp_tool(
                server,
                name,
                tools,
                call_arguments,
                execution_mode=execution_mode,
                execution_binding=execution_binding
                if isinstance(execution_binding, dict)
                else None,
            )

    outcome = await anyio.to_thread.run_sync(invoke)
    if binding_tool in _DIRECT_SLURM_SUBMIT_TOOLS and outcome.get("call_status") == "ok":
        payload = outcome.get("payload")
        if isinstance(payload, dict):
            source_arguments = nested_arguments if nested_arguments is not None else call_arguments
            _register_direct_slurm_submit_monitor(
                source_arguments, payload, codex_thread_id=thread_id
            )
    if outcome["call_status"] == "error":
        return mcp_error_call_result(outcome)
    receipt_arguments = nested_arguments if nested_arguments is not None else call_arguments
    return mcp_success_call_result(
        outcome["payload"], full_receipt=receipt_arguments.get("receipt_detail") == "full"
    )


async def run_sdk_mcp_server(server: str) -> None:
    await serve_sdk_mcp(server, build_tools(server), _handle_sdk_call_tool, runtime_server_version())
