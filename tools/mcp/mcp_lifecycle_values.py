"""Lifecycle response values, argument selection and stage evidence boundaries."""
from __future__ import annotations

from chem_mcp_shared import JsonDict
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import (
    _LIFECYCLE_PROTECTED_CONTEXT_FIELDS as _LIFECYCLE_PROTECTED_CONTEXT_FIELDS,
)
from mcp_tool_registry import build_tools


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
