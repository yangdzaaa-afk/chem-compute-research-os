"""Real-run artifact collection and its authorization accounting."""
from __future__ import annotations

import uuid
from pathlib import Path

from canonical_parsing import collect_canonical_sources
from chem_mcp_shared import JsonDict
from mcp_collection_files import (
    _validate_remote_collection_source_attestation_argument as _validate_remote_collection_source_attestation_argument,
)
from mcp_lifecycle_values import (
    lifecycle_mcp_acceptance_gap,
    lifecycle_planned_response,
    lifecycle_result_response,
    lifecycle_target_tool,
)
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import normalize_engine_name as normalize_engine_name
from mcp_remote_admission import validate_remote_authorization as validate_remote_authorization
from mcp_router_call import lifecycle_delegate_tool
from servers.authorization import record_project_execution, validate_project_lease_scope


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
        return _collect_original_submission(arguments, engine=engine,
                                            require_authenticated_source=require_authenticated_source)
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
    backend, target_args = _remote_collection_arguments(arguments, engine=engine)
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
    project_authorization: JsonDict | None = None
    if (
        backend != "local"
        and arguments.get("execute") is True
        and not optional_string(target_args.get("authorization_ticket_path"))
        and optional_string(arguments.get("project_root"))
    ):
        collect_remote_workdir = optional_string(target_args.get("remote_workdir"))
        project_authorization = validate_project_lease_scope(
            {**arguments, "project_root": arguments.get("project_root")},
            target=optional_string(arguments.get("target")),
            engine=engine,
            operation="collect",
            remote_paths=[collect_remote_workdir] if collect_remote_workdir else [],
            resources=dict(arguments.get("resources") or {}),
        )
        if project_authorization.get("status") != "authorized":
            return lifecycle_planned_response(
                engine=engine,
                action="collect",
                target_tool=lifecycle_target_tool("remote-transfer", tool, target_args),
                status="BLOCK",
                extra={
                    "blockers": list(project_authorization.get("blockers") or ["project_lease_required"]),
                    "authorization": project_authorization,
                    "authorization_required": True,
                    "transfer_execution_required": True,
                    "remote_artifact_transfer_executed": False,
                },
            )
        target_args.update(
            {
                "project_lease_path": project_authorization["lease_path"],
                "lease_id": project_authorization["lease_id"],
                "project_operation": "collect",
                "project_root": str(arguments["project_root"]),
            }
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
        if project_authorization is None:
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
    return _execute_collection(arguments, engine=engine, tool=tool, target_args=target_args,
        target_tool=target_tool, backend=backend, authorization_action=authorization_action,
        project_authorization=project_authorization, internal_ticket=internal_ticket)


def _collect_original_submission(arguments, *, engine, require_authenticated_source):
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


def _remote_collection_arguments(arguments, *, engine):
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
    for project_key in ("project_lease_path", "lease_id", "project_operation", "project_root", "project_engine"):
        if arguments.get(project_key) is not None:
            target_args[project_key] = arguments[project_key]
    target_args = {key: value for key, value in target_args.items() if value is not None}
    return backend, target_args


def _execute_collection(arguments, *, engine, tool, target_args, target_tool,
                        backend, authorization_action, project_authorization, internal_ticket):
    project_record_args: JsonDict | None = None
    if project_authorization is not None:
        project_record_args = {
            "project_lease_path": project_authorization["lease_path"],
            "lease_id": project_authorization["lease_id"],
            "project_root": str(arguments["project_root"]),
            "run_id": str(arguments.get("run_id") or f"collect.{uuid.uuid4().hex}"),
            "operation": "collect",
            "action": authorization_action,
            "engine": engine,
            "target": optional_string(arguments.get("target")),
            "task_path": target_args.get("remote_workdir"),
            "remote_paths": [str(target_args["remote_workdir"])],
            "resources": dict(arguments.get("resources") or {}),
        }
        started = record_project_execution(
            {**project_record_args, "event": "started", "status": "started"}
        )
        if started.get("status") != "ok":
            return lifecycle_planned_response(
                engine=engine,
                action="collect",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "blockers": started.get("blockers") or ["execution_record_not_saved"],
                    "project_authorization": started,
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
    if project_record_args is not None:
        execution_record = record_project_execution(
            {
                **project_record_args,
                "event": "completed" if transfer_executed else "failed",
                "status": result.get("status") or delegated.get("call_status") or "failed",
                "result_summary": result_status_text,
            }
        )
    else:
        execution_record = None
    return lifecycle_result_response(
        engine=engine,
        action="collect",
        target_tool=target_tool,
        delegated=delegated,
        extra={
            "artifact_promotion_performed": False,
            "collection_origin": "generic_remote_transfer",
            "source_issuance_authenticated": False,
            **({"project_authorization": project_authorization} if project_authorization else {}),
            **({"execution_record": execution_record} if execution_record else {}),
            **({"internal_authorization": internal_ticket} if internal_ticket else {}),
            "remote_artifact_transfer_executed": transfer_executed,
        },
    )
