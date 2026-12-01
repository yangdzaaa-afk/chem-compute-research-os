"""Existing execution outcome recording and explicit job cancellation."""
from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_execution_ports import run_remote_process as run_remote_process
from mcp_lifecycle_values import (
    lifecycle_boundary_fields,
    lifecycle_mcp_acceptance_gap,
    lifecycle_planned_response,
    lifecycle_result_response,
    lifecycle_target_tool,
)
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import normalize_engine_name as normalize_engine_name
from mcp_router_call import lifecycle_delegate_tool
from project_host import project_task_tools
from project_tasks import latest_task
from servers.authorization import AuthorizationTicketRootPolicyError


def _ssh_fallback_task_binding(arguments: JsonDict, job_ids: list[str]) -> tuple[JsonDict, JsonDict]:
    from output_identity import collected_file_identity
    from project_tasks import _safe_input_identity, hydrate_task
    from project_vasp import verify_project_scheduler_job

    task_arguments = {
        key: arguments[key]
        for key in ("project_root", "task_id", "target", "remote_workdir", "engine")
        if arguments.get(key) is not None
    }
    values, record = hydrate_task(task_arguments)
    if not record:
        raise ValueError("task_record_missing")
    input_hashes = {
        name: item["sha256"] for name, item in _safe_input_identity(record).items()
    }
    if not input_hashes or len(input_hashes) > 32:
        raise ValueError("ssh_fallback_bound_input_identity_required")
    unique_jobs = list(dict.fromkeys(job_ids))
    if len(unique_jobs) != 1:
        raise ValueError("ssh_fallback_concrete_job_required")
    if record.get("job_ids") not in ([], unique_jobs):
        raise ValueError("ssh_fallback_task_job_conflict")
    context = record.get("context", {})
    if context.get("target") != arguments.get("target") or context.get("remote_workdir") != arguments.get(
        "remote_workdir"
    ) or context.get("backend") != "remote":
        raise ValueError("ssh_fallback_task_remote_context_required")
    scheduler_workdir = context.get("scheduler_workdir") or context["remote_workdir"]
    remote_root = str(context.get("remote_root") or "")
    if (
        not remote_root.startswith("/")
        or not scheduler_workdir.startswith(remote_root.rstrip("/") + "/")
    ):
        raise ValueError("ssh_fallback_task_scheduler_workdir_conflict")
    project_root = Path(record["project_root"])
    scp_artifacts = arguments.get("scp_artifacts") or []
    verified_artifacts = []
    if scp_artifacts:
        paths = {item["name"]: Path(item["local_path"]) for item in scp_artifacts}
        if any(
            not path.is_absolute() or not path.is_relative_to(project_root) or ".." in path.parts
            for path in paths.values()
        ):
            raise ValueError("scp_artifact_path_outside_project")
        try:
            identities = collected_file_identity({"artifacts": scp_artifacts}, project_root=project_root)
        except OSError as error:
            raise ValueError("scp_artifact_read_failed") from error
        verified_artifacts = [
            {"name": name, "local_path": paths[name].relative_to(project_root).as_posix(), **identity}
            for name, identity in sorted(identities.items())
        ]
    checked = verify_project_scheduler_job(
        {**values, "job_id": unique_jobs[0], "execute": True},
        run_remote_process,
        project=project_root,
        input_hashes=input_hashes,
        scheduler_workdir=scheduler_workdir,
    )
    if checked.get("status") != "verified":
        raise ValueError((checked.get("blockers") or ["ssh_fallback_job_not_verified"])[0])
    if checked["job_identity"].get("scheduler_workdir") != scheduler_workdir:
        raise ValueError("ssh_fallback_task_scheduler_workdir_conflict")
    return record, {
        "input_hashes": input_hashes,
        "scheduler_state": checked["scheduler_state"],
        "scheduler_terminal_confirmed": checked["scheduler_terminal_confirmed"],
        **({"scheduler_exit_code": checked["scheduler_exit_code"]} if "scheduler_exit_code" in checked else {}),
        "job_identity": checked["job_identity"],
        **({"scp_artifacts": verified_artifacts} if verified_artifacts else {}),
    }


def _missing_successful_submit_receipt_fields(arguments: JsonDict) -> list[str]:
    receipt = arguments.get("job_receipt") or {}
    receipt_status = str(receipt.get("status") or "").strip().lower()
    receipt_return_code = receipt.get("return_code", arguments.get("return_code"))
    receipt_job_ids = [
        str(value) for value in receipt.get("job_ids") or [] if value is not None
    ]
    if receipt.get("job_id") is not None:
        receipt_job_ids.append(str(receipt["job_id"]))
    receipt_job_ids.extend(
        str(value) for value in arguments.get("job_ids") or [] if value is not None
    )
    if arguments.get("job_id") is not None:
        receipt_job_ids.append(str(arguments["job_id"]))

    missing = []
    if arguments.get("dry_run") is not False:
        missing.append("dry_run=false")
    if type(receipt_return_code) is not int or receipt_return_code != 0:
        missing.append("job_receipt.return_code=0")
    if not receipt_job_ids:
        missing.append("job_receipt.job_id_or_job_ids")
    if receipt_status in {"", "failed", "error", "blocked", "denied", "cancelled"}:
        missing.append("job_receipt.status=successful_submit")
    return missing


def chem_compute_real_run_record(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    fallback = arguments.get("execution_source") == "ssh_fallback"
    supported_engines = ["vasp", "gaussian", "md", "ml"] if fallback else ["vasp", "gaussian"]
    if engine not in supported_engines:
        return lifecycle_planned_response(
            engine=engine,
            action="record",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": supported_engines},
        )
    target_args = {
        key: arguments[key]
        for key in [
            "ticket_path",
            "project_lease_path",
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
            "target",
            "execution_source",
            "command_sha256",
            "remote_workdir",
            "resources",
            "dry_run",
            "job_receipt",
        ]
        if key in arguments and arguments[key] is not None
    }
    if target_args.get("project_lease_path"):
        target_args["engine"] = engine
        if arguments.get("project_root"):
            target_args["project_root"] = arguments["project_root"]
    binding_key = "project_lease_path" if target_args.get("project_lease_path") else "ticket_path"
    missing = [
        key
        for key in [binding_key, "run_id", "command", "status"]
        if not optional_string(target_args.get(key))
    ]
    if arguments.get("scp_artifacts") and not arguments.get("task_id"):
        missing.append("task_id")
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
    if fallback:
        receipt = target_args.get("job_receipt") or {}
        job_ids.extend(str(item) for item in receipt.get("job_ids") or [])
        if receipt.get("job_id"):
            job_ids.append(str(receipt["job_id"]))
    if not job_ids and not (fallback and (target_args.get("dry_run") is True or target_args.get("status") == "failed")):
        missing_evidence.append("job_id_or_job_ids")
    if not fallback and not [str(item) for item in target_args.get("artifact_ids") or []]:
        missing_evidence.append("artifact_ids")
    if (
        target_args.get("return_code") is None
        and not optional_string(target_args.get("outcome_summary"))
        and not optional_string(target_args.get("qualification_status"))
        and not (fallback and isinstance(target_args.get("job_receipt"), dict) and type(target_args["job_receipt"].get("return_code")) is int)
    ):
        missing_evidence.append("outcome_summary_or_return_code")
    if arguments.get("execute") is True and missing_evidence:
        extra = {
            "blockers": ["record_required_evidence_missing"],
            "missing_evidence": missing_evidence,
            "record_side_effect_executed": False,
            "remote_or_scheduler_side_effects_executed": False,
            "record_is_claim_evidence": False,
            "claim_release_performed": False,
        }
        if fallback:
            extra["missing_fields"] = _missing_successful_submit_receipt_fields(target_args)
        return lifecycle_planned_response(
            engine=engine,
            action="record",
            target_tool=target_tool,
            status="BLOCK",
            extra=extra,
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
    authorization_path = Path(str(target_args[binding_key])).expanduser()
    if not authorization_path.is_file():
        return lifecycle_planned_response(
            engine=engine,
            action="record",
            target_tool=target_tool,
            status="BLOCK",
            extra={
                "blockers": [
                    "project_lease_path_missing" if binding_key == "project_lease_path"
                    else "authorization_ticket_path_missing"
                ],
                binding_key: str(authorization_path),
                "record_side_effect_executed": False,
                "remote_or_scheduler_side_effects_executed": False,
                "record_is_claim_evidence": False,
                "claim_release_performed": False,
            },
        )
    task_binding = None
    if arguments.get("task_id"):
        try:
            missing_receipt_fields = _missing_successful_submit_receipt_fields(target_args)
            successful_submit_receipt = fallback and not missing_receipt_fields
            if not successful_submit_receipt:
                raise ValueError("ssh_fallback_successful_submit_receipt_required")
            task_record, task_binding = _ssh_fallback_task_binding(
                {**arguments, "engine": engine}, job_ids
            )
            target_args.update(
                task_id=task_record["task_id"],
                project_root=task_record["project_root"],
                input_hashes=task_binding["input_hashes"],
            )
            if task_binding.get("scp_artifacts"):
                target_args["scp_artifacts"] = task_binding["scp_artifacts"]
        except (AuthorizationTicketRootPolicyError, ValueError) as error:
            return lifecycle_planned_response(
                engine=engine,
                action="record",
                target_tool=target_tool,
                status="BLOCK",
                extra={
                    "blockers": [str(error)],
                    "record_side_effect_executed": False,
                    "task_record_attached": False,
                    **(
                        {"missing_fields": missing_receipt_fields}
                        if str(error) == "ssh_fallback_successful_submit_receipt_required"
                        else {}
                    ),
                },
            )
    delegated = lifecycle_delegate_tool(
        server="authorization",
        tool="authorization_record_execution",
        arguments=target_args,
    )
    result = delegated.get("result") if isinstance(delegated.get("result"), dict) else {}
    record_written = delegated.get("call_status") == "ok" and result.get("status") == "ok"
    wrote_event = record_written and result.get("record_reused") is not True
    task_evidence: JsonDict = {}
    if record_written and task_binding is not None:
        from project_tasks import save_task_event

        job_id = task_binding["job_identity"]["job_id"]
        evidence = {
            **task_binding,
            "execution_source": "ssh_fallback",
            "run_id": target_args["run_id"],
            "authorization_record_path": result["record_path"],
            "command_sha256": target_args["command_sha256"],
            "return_code": target_args["job_receipt"]["return_code"],
            "recorded_at": (result.get("record") or {}).get("recorded_at"),
        }
        task_evidence = {"task_id": task_record["task_id"], "task_record_attached": True}
        previous_evidence = task_record.get("ssh_fallback_execution") or {}
        older_receipt = (
            result.get("record_reused") is True
            and evidence["recorded_at"]
            and previous_evidence.get("recorded_at")
            and evidence["recorded_at"] < previous_evidence["recorded_at"]
        )
        if older_receipt:
            task_evidence["task_record_superseded"] = True
        elif previous_evidence.get("run_id") != evidence["run_id"]:
            task_key = {"project_root": task_record["project_root"], "task_id": task_record["task_id"]}
            try:
                task_evidence["task_record_ref"] = save_task_event(
                    task_key,
                    action="record_ssh_fallback",
                    result={
                        "status": task_record["status"] if task_record.get("job_ids") else "observed",
                        "job_id": job_id,
                        "scheduler_terminal_confirmed": task_binding[
                            "scheduler_terminal_confirmed"
                        ],
                        "submission_uncertain": False,
                        "qualification_ceiling": task_record.get("qualification_ceiling"),
                        "failure_diagnosis": task_record.get("failure_diagnosis"),
                        "ssh_fallback_execution": evidence,
                    },
                    expected_event_id=task_record["event_id"],
                )
                wrote_event = True
            except (OSError, ValueError) as error:
                if str(error) == "task_context_changed_during_operation":
                    now = latest_task(task_key) or {}
                    attached = now.get("ssh_fallback_execution") or {}
                    if attached.get("run_id") == evidence["run_id"] and now.get("job_ids") == [job_id]:
                        task_evidence["task_record_reused"] = True
                if not task_evidence.get("task_record_reused"):
                    task_evidence.update(
                        task_record_attached=False,
                        blockers=["ssh_fallback_task_record_attach_failed"],
                    )
        else:
            task_evidence["task_record_reused"] = True
    return {
        "status": "ok" if record_written and task_evidence.get("task_record_attached") is not False else "BLOCK",
        "schema_version": "chem_compute_real_run_record.v1",
        "engine": engine,
        "action": "record",
        "target_tool": target_tool,
        "result": delegated.get("result"),
        "target_call_status": delegated.get("call_status"),
        "target_result_status": result.get("status"),
        "side_effects_executed": wrote_event,
        "mutating_side_effects_executed": wrote_event,
        "record_side_effect_executed": wrote_event,
        "remote_or_scheduler_side_effects_executed": False,
        "record_is_claim_evidence": False,
        "claim_release_performed": False,
        **task_evidence,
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
