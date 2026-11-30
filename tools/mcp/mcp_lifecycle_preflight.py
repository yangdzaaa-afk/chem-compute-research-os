"""Real-run preflight with resource and environment observations."""
from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_lifecycle_values import (
    lifecycle_boundary_fields,
    lifecycle_filtered_target_arguments,
    lifecycle_planned_response,
    lifecycle_required_fields_missing,
    lifecycle_target_result_is_blocking,
    lifecycle_target_tool,
)
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import normalize_engine_name as normalize_engine_name
from mcp_remote_admission import validate_remote_authorization as validate_remote_authorization
from mcp_router_call import lifecycle_delegate_tool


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
