"""MCP argument validation, mode scope, dispatch and lifecycle handoff."""
from __future__ import annotations

from chem_compute_core.execution_mode import (
    ExecutionMode,
    configured_execution_mode,
    execution_mode_scope,
    normalize_execution_mode,
)
from chem_mcp_shared import JsonDict, ToolSpec
from daily_execution import call_with_output_guard, local_output_block
from execution_authority import (
    active_decision_authority_receipt,
    active_decision_context,
    active_execution_attempt,
    authority_error,
    decision_authority_scope,
    execution_attempt_scope,
    execution_authority_required,
    internal_execution_scope_active,
    readback_decision_authority,
)
from mcp_authority_runtime import (
    _authority_error_with_diagnostics,
    _ensure_controlled_authority,
    authority_configuration_status,
)
from mcp_lifecycle_binding import (
    _auto_execution_binding,
    _execution_lifecycle_authority,
    _prepare_execution_lifecycle,
    _record_execution_lifecycle,
)
from mcp_operation_values import optional_string as optional_string
from mcp_results import canonical_mcp_error as canonical_mcp_error
from mcp_results import mcp_business_result_status as mcp_business_result_status
from mcp_schemas import mcp_expected_fields as mcp_expected_fields
from mcp_schemas import mcp_tool_input_schema as mcp_tool_input_schema
from mcp_schemas import normalize_tool_call_name as normalize_tool_call_name
from mcp_schemas import validate_mcp_arguments as validate_mcp_arguments
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    authorization_root_error_payload,
    project_authorization_scope,
)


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
    from chem_compute_campaign.queued_recipe import diagnostic_exception_message

    details: JsonDict = {
        "exception_type": type(exc).__name__,
        "exception_message": diagnostic_exception_message(str(exc)),
    }
    exception_code = getattr(exc, "code", None)
    if exception_code is not None:
        details["exception_code"] = exception_code
    if lifecycle_error is not None:
        details["execution_lifecycle"] = lifecycle_error
    return details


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
