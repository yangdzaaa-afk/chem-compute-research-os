"""Project-scoped daily VASP and Gaussian submission using existing engine runners."""
from __future__ import annotations

import uuid
from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_identity import runtime_server_version as runtime_server_version
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import _project_facade_projection as _project_facade_projection
from mcp_vasp_prepare import VASP_INPUT_BUNDLE_FILES as VASP_INPUT_BUNDLE_FILES
from servers.authorization import (
    authorization_record_execution,
    record_project_execution,
    validate_project_lease_scope,
)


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
    if engine == "vasp":
        saved_plan = arguments.get("_project_preparation_plan") or {}
        arguments = dict(arguments)
        for field in (
            "adsorption_scientific_policy", "adsorption_scientific_review",
            "xy_centering_policy", "xy_centering_reference", "xy_centering_anchor_indices",
        ):
            if field not in arguments and saved_plan.get(field) is not None:
                arguments[field] = saved_plan[field]
    prepared_plan = (
        arguments.get("_project_preparation_plan")
        if engine == "vasp" and arguments.get("execute") is True
        else None
    )
    if prepared_plan:
        arguments = {
            **arguments,
            "resources": {**prepared_plan["resources"], **(arguments.get("resources") or {})},
        }
        for field in ("launcher", "module", "executable", "authorized_nodes", "jobsub"):
            if field not in arguments and prepared_plan.get(field) is not None:
                arguments[field] = prepared_plan[field]
    daily_arguments = {
        **arguments,
        "workdir": remote_workdir,
        "dry_run": arguments.get("execute") is not True,
    }
    ticket: JsonDict | None = None
    project_authorization: JsonDict | None = None
    run_id = "daily." + uuid.uuid4().hex
    record_args: JsonDict = {}
    if arguments.get("execute") is True:
        legacy_ticket = optional_string(arguments.get("authorization_ticket_path"))
        if not legacy_ticket:
            project_authorization = validate_project_lease_scope(
                {**arguments, "project_root": str(project_root)},
                target=optional_string(arguments.get("target")),
                engine=engine,
                operation="submit",
                remote_paths=[remote_workdir],
                resources=dict(arguments.get("resources") or {}),
            )
            if project_authorization.get("status") != "authorized":
                return _project_facade_projection(
                    action="submit",
                    project_root=project_root,
                    task_id=task_id,
                    engine=engine,
                    workdir=workdir,
                    backend=backend,
                    delegated=project_authorization,
                    execution_allowed=False,
                )
            daily_arguments["project_lease_path"] = project_authorization["lease_path"]
            daily_arguments["lease_id"] = project_authorization["lease_id"]
            daily_arguments["project_operation"] = "submit"
            daily_arguments.setdefault("remote_root", project_authorization.get("remote_root"))
            record_args = {
                "project_lease_path": project_authorization["lease_path"],
                "lease_id": project_authorization["lease_id"],
                "project_root": str(project_root),
                "target": arguments.get("target"),
                "run_id": run_id,
                "action": action,
                "operation": "submit",
                "engine": engine,
                "task_path": remote_workdir,
                "remote_paths": [remote_workdir],
                "resources": dict(arguments.get("resources") or {}),
                "result_summary": f"{runtime_server_version()} task={task_id} workdir={remote_workdir}",
            }
            started = record_project_execution({**record_args, "event": "started", "status": "started"})
        else:
            ticket = {
                "status": "authorized",
                "ticket_path": legacy_ticket,
            }
            daily_arguments["authorization_ticket_path"] = legacy_ticket
            record_args = {
                "ticket_path": legacy_ticket,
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
        result = (
            daily_vasp_submit(daily_arguments, expected_plan=prepared_plan)
            if prepared_plan
            else submit(daily_arguments)
        )
    except Exception as exc:
        submission_attempted = ticket is not None or project_authorization is not None
        result = {
            "status": "uncertain" if submission_attempted else "BLOCK",
            "blockers": ["daily_execution_error_check_remote_before_retry"],
            "submission_attempted": submission_attempted,
            "submission_performed": False,
            "exception_type": type(exc).__name__,
            "retry_permitted": False,
        }
    if project_authorization is not None:
        try:
            result["execution_record"] = record_project_execution(
                {
                    **record_args,
                    "event": "completed" if result.get("submission_performed") else "failed",
                    "status": result["status"],
                    "job_id": result.get("job_id"),
                    "job_ids": [result["job_id"]] if result.get("job_id") else [],
                }
            )
            if result["execution_record"].get("status") != "ok":
                result["recording_error"] = "project_execution_record_not_saved"
                result["retry_permitted"] = False
        except Exception as exc:
            result["recording_error"] = type(exc).__name__
            result["retry_permitted"] = False
    elif ticket is not None:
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
            "source_mode": (
                "real.remote" if result.get("submission_attempted") or result.get("submission_performed")
                else "preview" if arguments.get("execute") is not True else "unknown"
            ),
            "scheduler_accepted": result.get("submission_performed") is True and bool(result.get("job_id")),
            "scheduler": "slurm",
            "run_id": run_id,
            "details": {"submission": result},
        },
    )


def _project_facade_prepare_and_submit_vasp(arguments: JsonDict, *, project_root: Path, task_id: str, workdir: Path, backend: str, submit, prepare) -> JsonDict:
    # The caller already holds the submit reservation. Reuse the prepare handler
    # without recording a second project operation under that reservation.
    prepare_arguments = {key: value for key, value in arguments.items() if key != "preflight_arguments"}
    prepared = prepare(prepare_arguments)
    execute = arguments.get("execute") is True
    stages = prepared.get("prepare_stages") or {}
    plan = prepared.get("preparation_plan") or {}
    matched_identity = prepared.get("input_identity") or {}
    staged_identity = stages.get("input_identity") or {}
    evidence = {
        key: prepared[key]
        for key in ("prepare_stages", "files_written", "input_identity", "model_identity", "adsorption_scientific_review")
        if key in prepared
    }
    if execute and prepared["status"] == "planned" and (
        stages.get("readback_verified") is not True
        or not set(VASP_INPUT_BUNDLE_FILES) <= set(staged_identity)
        or not plan
        or any(
            identity.get("sha256") != matched_identity.get(name, {}).get("sha256")
            or (
                identity.get("bytes") is not None
                and identity["bytes"] != matched_identity.get(name, {}).get("bytes")
            )
            for name, identity in staged_identity.items()
        )
    ):
        prepared = {
            **prepared,
            "status": "blocked",
            "blockers": ["prepared_vasp_input_readback_changed"],
        }
    if not execute or prepared["status"] != "planned":
        return _project_facade_projection(
            action="submit",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=prepared,
            execution_allowed=not execute and prepared["status"] == "planned",
            execute_requested=execute,
            extra=evidence,
        )
    submitted = submit(
        {
            **arguments,
            "_project_preparation_plan": plan,
            "expected_input_identity": matched_identity,
        },
        project_root=project_root,
        task_id=task_id,
        engine="vasp",
        workdir=workdir,
        backend=backend,
    )
    actual = (submitted.get("details") or {}).get("submission") or {}
    if (actual.get("adsorption_centering") or {}).get("published"):
        evidence["source_input_identity"] = evidence.get("input_identity")
        evidence["input_identity"] = actual["input_identity"]
        evidence["adsorption_centering"] = actual["adsorption_centering"]
        if evidence.get("model_identity"):
            from chem_compute_vasp.model_identity import bind_model_identity

            evidence["model_identity"] = bind_model_identity(arguments.get("scientific_spec"), actual["input_identity"])
    return {**submitted, **evidence, "preparation_plan": plan}
