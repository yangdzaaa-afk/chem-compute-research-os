"""Durable project-action tracking and projection handoff."""
from __future__ import annotations

import os
import re
import uuid
from functools import wraps
from pathlib import Path

from chem_compute_core.runtime_support import JsonDict

from chem_compute_ops.project_authorization import AuthorizationTicketRootPolicyError
from chem_compute_ops.task_record_storage import task_record_receipt


def project_task_call(handler, *, action_name: str | None = None):
    @wraps(handler)
    def tracked(arguments):
        from chem_compute_ops.project_task_store import (
            _calculation_id,
            _completed_local_mlip,
            _completed_mlip_batch,
            _mlip_request_fields,
            _no_monitor,
            _safe_authority_text,
            _safe_input_identity,
            _same_submission_request,
            _submission_request_arguments,
            _task_authority_dsn,
            hydrate_task,
            latest_task,
            read_task_record,
            save_task_event,
            task_directory,
            task_integrations,
            task_recovery_card,
        )

        action = action_name or handler.__name__.rsplit("_", 1)[-1]
        if arguments.get("task_id") and not arguments.get("project_root"):
            arguments = {**arguments, "project_root": os.environ.get("CHEM_COMPUTE_PROJECT_ROOT") or str(Path.cwd())}
        background_monitor_fields = (
            "background_monitor",
            "codex_thread_id",
            "monitor_max_seconds",
            "monitor_poll_seconds",
            "monitor_options",
        )
        background_monitor_options = {
            key: arguments[key] for key in background_monitor_fields if key in arguments
        }
        arguments = {
            key: value
            for key, value in arguments.items()
            if key not in background_monitor_fields and key != "_project_preparation_plan"
        }
        execute = arguments.get("execute") is True and arguments.get("dry_run") is not True

        def early_failure(error: Exception) -> JsonDict:
            from chem_compute_core.execution_mode import (
                active_execution_mode,
                configured_execution_mode,
                normalize_execution_mode,
            )

            try:
                mode = (
                    active_execution_mode()
                    or normalize_execution_mode(
                        arguments.get("execution_mode"), default=configured_execution_mode()
                    )
                ).value
            except ValueError:
                mode = configured_execution_mode().value
            cause = getattr(error, "__cause__", None)
            details = {
                "exception_type": type(error).__name__,
                "message": _safe_authority_text(str(error)),
            }
            if cause is not None:
                details["cause_type"] = type(cause).__name__
                sqlstate = getattr(cause, "sqlstate", None)
                if isinstance(sqlstate, str) and re.fullmatch(r"[0-9A-Z]{5}", sqlstate):
                    details["sqlstate"] = sqlstate
                # Report useful connection diagnostics without copying libpq's
                # arbitrary message, which can contain credentials or DSNs.
                message = str(cause).lower()
                details["reason"] = next(
                    (
                        label
                        for marker, label in (
                            ("authentication", "authentication_failed"),
                            ("connection refused", "connection_refused"),
                            ("timeout", "connection_timeout"),
                            ("timed out", "connection_timeout"),
                            ("ssl", "tls_failure"),
                            ("could not translate host", "host_resolution_failed"),
                        )
                        if marker in message
                    ),
                    "unclassified",
                )
            database_error = str(error) == "durable state database connect failed"
            if database_error:
                details.update(
                    stage="connect",
                    configuration_source="CHEM_COMPUTE_TASK_AUTHORITY_DSN",
                )
            return {
                "contract_version": "chem.mcp.project-facade.v1",
                "status": "blocked",
                "action": action,
                "project_root": arguments.get("project_root"),
                "task_id": arguments.get("task_id") or arguments.get("task"),
                "engine": str(arguments.get("engine") or "unknown"),
                "backend": arguments.get("backend"),
                "workdir": arguments.get("workdir") or arguments.get("remote_workdir"),
                "execution_mode": mode,
                "run_id": f"run.{mode}.{uuid.uuid4().hex[:16]}",
                "execution_allowed": False,
                "execute_requested": bool(arguments.get("execute") is True),
                "execution_performed": False,
                "quality_status": "not_evaluated",
                "scientific_warnings": [],
                "evidence_level": "none",
                "blockers": [str(error)],
                "details": {"task_authority_error": details},
                "next_step": (
                    "先恢复持久化状态服务。然后重试当前项目入口。"
                    if database_error
                    else "根据 task_authority_error 核对任务上下文。然后重试当前项目入口。"
                ),
                "side_effects_executed": False,
                "mutating_side_effects_executed": False,
                "can_promote_to_success": False,
                "source_mode": "preview" if not execute else "mcp.handler",
                "files_written": False,
                "scientific_qualification_passed": False,
                "claim_release_allowed": False,
            }

        def finish(call_arguments, result):
            if result.get("recording_error"):
                return {**result, "workbench_projection_error": "task_record_not_committed"}
            return _record_workbench_projection(
                call_arguments,
                action=action,
                result=result,
            )

        def blocked_projection(call_arguments, result, *, execution_mode=None):
            """Keep durable-wrapper short-circuits within the public facade contract."""
            mode_value = execution_mode
            if hasattr(mode_value, "value"):
                execution_mode = mode_value.value
            else:
                execution_mode = str(call_arguments.get("execution_mode") or "assist")
            project_root = call_arguments.get("project_root")
            task_id = call_arguments.get("task_id") or call_arguments.get("task")
            backend = call_arguments.get("backend")
            workdir = call_arguments.get("workdir") or call_arguments.get("remote_workdir")
            blockers = result.get("blockers")
            if not isinstance(blockers, list):
                blockers = ["project_operation_blocked"]
            return {
                "contract_version": "chem.mcp.project-facade.v1",
                "status": result.get("status", "blocked"),
                "action": action,
                "project_root": project_root,
                "task_id": task_id,
                "engine": str(call_arguments.get("engine") or "unknown"),
                "backend": backend,
                "workdir": workdir,
                "execution_mode": execution_mode,
                "run_id": f"run.{execution_mode}.blocked.{uuid.uuid4().hex[:16]}",
                "execution_allowed": False,
                "execute_requested": call_arguments.get("execute") is True,
                "execution_performed": False,
                "files_written": False,
                "quality_status": "not_evaluated",
                "scientific_warnings": [],
                "evidence_level": "none",
                "blockers": [str(value) for value in blockers],
                "next_step": (
                    "沿用已确认的作业编号，等待监控事件或按需查看状态。"  # noqa: RUF001
                    if result.get("status") == "already_running"
                    else "提交结果尚未确认，先对账，不要重复提交。"  # noqa: RUF001
                    if result.get("status") == "uncertain"
                    else "先处理阻塞原因, 再重复当前项目入口。"
                ),
                "details": {
                    "task_card": result.get("task_card"),
                    "job_ids": result.get("job_ids") or [],
                },
                "side_effects_executed": False,
                "mutating_side_effects_executed": False,
                "can_promote_to_success": False,
                **{
                    key: value
                    for key, value in result.items()
                    if key not in {"status", "blockers"}
                },
            }

        if action == "prepare" and (
            not arguments.get("project_root") or not arguments.get("task_id")
        ):
            return handler(arguments)
        try:
            from chem_compute_core.execution_mode import (
                ExecutionMode,
                active_execution_mode,
                configured_execution_mode,
                normalize_execution_mode,
            )

            mode = active_execution_mode() or normalize_execution_mode(
                arguments.get("execution_mode"), default=configured_execution_mode()
            )
            # Daily previews can reuse local pins without connecting to a configured remote store.
            offline_preview = (
                action in {"prepare", "submit"}
                and not execute
                and mode is not ExecutionMode.CONTROLLED
                and _task_authority_dsn()
            )
            if offline_preview:
                hydrated, record = dict(arguments), None
            elif action == "prepare" and _safe_authority_text(arguments.get("input_revision_reason")):
                hydrated, record = hydrate_task(arguments, revise_unsubmitted=True)
            else:
                hydrated, record = hydrate_task(arguments)
        except AuthorizationTicketRootPolicyError as exc:
            if exc.code == "evidence_root_not_configured":
                return finish(arguments, handler(arguments))
            return finish(arguments, {"status": "blocked", "blockers": [exc.code]})
        except (ValueError, OSError) as exc:
            return finish(arguments, early_failure(exc))
        if hydrated.get("backend") == "local" and action in {"analyze", "collect"}:
            hydrated.pop("remote_workdir", None)
        if action == "submit" and execute and record and record.get("mlip_batch"):
            batch = record["mlip_batch"]
            supplied = _mlip_request_fields(arguments)
            same_request = all(batch["request_fields"].get(key) == value for key, value in supplied.items())
            card = task_recovery_card(record)
            return finish(hydrated, blocked_projection(hydrated, {
                "status": card["stage"] if same_request else "blocked",
                "blockers": [] if same_request else ["completed_mlip_batch_request_changed"],
                "submission_reused": same_request,
                "retry_permitted": False,
                "next_action": card["next_action"] if same_request else "new_task",
                "task_card": card,
                **({"result_summary": batch["result_summary"]} if same_request else {}),
                "calculation_id": _calculation_id(record),
            }, execution_mode=mode))
        if (
            action in {"prepare", "submit"}
            and execute
            and record
            and (record.get("job_ids") or record.get("submission_uncertain"))
        ):
            if (
                action == "submit"
                and record.get("job_ids")
                and not record.get("submission_uncertain")
                and _same_submission_request(arguments, record)
            ):
                jobs = [str(job) for job in record["job_ids"]]
                card = task_recovery_card(record)
                reused_status = (
                    card["stage"] if record.get("scheduler_terminal_confirmed") else "already_running"
                )
                return finish(
                    hydrated,
                    blocked_projection(
                        hydrated,
                        {
                            "status": reused_status,
                            "job_id": jobs[0],
                            "job_ids": jobs,
                            "blockers": [],
                            "submission_reused": True,
                            "submission_uncertain": False,
                            "scheduler_terminal_confirmed": record.get("scheduler_terminal_confirmed", False),
                            "retry_permitted": False,
                            "task_card": card,
                            "input_identity": _safe_input_identity(record),
                            "calculation_id": _calculation_id(record),
                            "background_monitor": record.get("background_monitor"),
                            "next_action": card["next_action"],
                        },
                        execution_mode=mode,
                    ),
                )
            return finish(
                hydrated,
                blocked_projection(
                    hydrated,
                    {
                        "status": "uncertain" if record.get("submission_uncertain") else "blocked",
                        "blockers": ["task_submission_requires_reconciliation"],
                        "job_ids": record.get("job_ids", []),
                        "retry_permitted": False,
                        "next_action": "reconcile",
                        "submission_uncertain": bool(record.get("submission_uncertain")),
                        "task_card": {**task_recovery_card(record), "next_action": "reconcile"},
                    },
                    execution_mode=mode,
                ),
            )
        if hydrated.get("project_root") and hydrated.get("task_id") and action in {"prepare", "submit"}:
            try:
                from chem_compute_ops.project_layout import bind_project_paths

                if not (record and record.get("job_ids") and not execute):
                    hydrated = bind_project_paths(
                        hydrated, action=action, record=record, persist=execute,
                        read_authority=not offline_preview,
                    )
            except (ValueError, OSError) as exc:
                return finish(hydrated, early_failure(exc))
        if action == "submit" and execute:
            directory, _project = task_directory(hydrated)
            directory.mkdir(parents=True, exist_ok=True)
            reservation = directory / "submit-reservation"
            try:
                with reservation.open("x", encoding="utf-8") as handle:
                    handle.write("Submission reserved; reconcile before any retry.\n")
            except FileExistsError:
                return finish(
                    hydrated,
                    blocked_projection(
                        hydrated,
                        {
                            "status": "uncertain",
                            "blockers": ["task_submission_requires_reconciliation"],
                            "retry_permitted": False,
                            "next_action": "reconcile",
                            "submission_uncertain": True,
                        },
                        execution_mode=mode,
                    ),
                )
            try:
                save_task_event(
                    hydrated,
                    action="submit_intent",
                    result={"status": "started", "submission_uncertain": True},
                    expected_record=record or {},
                )
            except ValueError as exc:
                if str(exc) == "task_context_changed_during_operation":
                    reservation.unlink(missing_ok=True)
                    return finish(hydrated, early_failure(exc))
                raise
        try:
            result = handler(hydrated)
        except Exception:
            finish(
                hydrated,
                {"status": "blocked", "blockers": ["project_operation_interrupted"]},
            )
            raise
        # Only our exact committed event may supply the calculation binding.
        # Engine output or a later concurrent latest-task record is not that event.
        result.pop("calculation_id", None)
        retained_pin = result.pop("_retained_vasp_collection_pin", None)
        if execute:
            if action == "submit" and (
                _completed_mlip_batch(result, _submission_request_arguments(hydrated))
                or _completed_local_mlip(result, _submission_request_arguments(hydrated))
            ):
                result["status"] = "completed"
            outcome = dict(result)
            if retained_pin is not None:
                outcome["_retained_vasp_collection_pin"] = retained_pin
            if (
                action == "analyze" or "intermediate_observation_status" in result
            ) and not result.get("output_identity"):
                # This attempt did not bind parsed bytes; do not label it with a
                # prior successful parser's identity, even within the same run.
                outcome.update(output_identity={}, output_origin=None, parser_contract=None)
            if action == "submit":
                submission = (result.get("details") or {}).get("submission") or {}
                if submission.get("input_identity"):
                    outcome["input_identity"] = submission["input_identity"]
                outcome["submission_uncertain"] = bool(
                    result.get("submission_uncertain")
                    or result.get("status") == "uncertain"
                    or (submission.get("submission_attempted") and not result.get("job_id"))
                )
                if (
                    not result.get("job_id")
                    and not outcome["submission_uncertain"]
                    and str(result.get("status", "")).lower() in {"block", "blocked", "denied"}
                ):
                    reservation.unlink(missing_ok=True)
            try:
                reference = save_task_event(
                    hydrated,
                    action=action,
                    result=outcome,
                    expected_record=(record or {})
                    if action in {"prepare", "status", "collect", "analyze", "assess"}
                    else None,
                )
                result.update(task_record_receipt(reference))
                saved = read_task_record(reference, hydrated)
                result["task_id"] = saved["task_id"]
                result["calculation_id"] = _calculation_id(saved)
                if action != "prepare" or not result.get("input_identity"):
                    result["input_identity"] = _safe_input_identity(saved)
                result["task_card"] = task_recovery_card(saved)
                for key in (
                    "output_identity",
                    "output_origin",
                    "parser_contract",
                    "analysis_id",
                    "assessment",
                    "analysis_input_identity",
                    "parser_parameters",
                    "scientific_qualification_passed",
                    "publication_ready",
                ):
                    result[key] = saved.get(key)
                result["event_id"] = saved.get("event_id")
                result["task_event_recorded_at_ns"] = saved["recorded_at_ns"]
                if action == "submit" and (saved.get("mlip_batch") or _completed_local_mlip(
                    result, _submission_request_arguments(hydrated)
                )):
                    reservation.unlink(missing_ok=True)
            except (ValueError, OSError) as exc:
                result["recording_error"] = str(exc)
                result["retry_permitted"] = False
                if retained_pin is not None:
                    result.update(
                        status="blocked",
                        execution_allowed=False,
                        output_identity={},
                        output_origin=None,
                        parser_contract=None,
                        analysis_id=None,
                    )
                    result["blockers"] = [*(result.get("blockers") or []), str(exc)]
            if action == "submit" and (result.get("task_record_ref") or result.get("task_record_path")) and not result.get(
                "recording_error"
            ):
                monitor_arguments = {
                    **_submission_request_arguments(hydrated),
                    **background_monitor_options,
                    **{key: result[key] for key in ("task_record_ref", "task_record_path") if key in result},
                }
                try:
                    native_plan = hydrated.get("_project_preparation_plan") or {}
                    if native_plan.get("engine_adapter_version") and background_monitor_options.get("background_monitor") is not True:
                        monitored = _no_monitor(monitor_arguments, result)
                    else:
                        monitored = task_integrations().register_monitor(monitor_arguments, result)
                    if isinstance(monitored, dict):
                        if "background_monitor" in monitored:
                            result = monitored
                        else:
                            result["background_monitor"] = monitored
                    monitor_state = result.get("background_monitor")
                    monitor_status = (
                        monitor_state.get("status") if isinstance(monitor_state, dict) else None
                    )
                    monitor_started = result.get("submit_executed") is True or result.get(
                        "submission_performed"
                    ) is True
                    if (
                        monitor_started
                        and monitor_status
                        in {
                            "registered",
                            "started",
                            "already_registered",
                            "failed",
                            "skipped",
                        }
                        and (
                            monitor_status in {"failed", "skipped"}
                            or monitor_state.get("monitor_id")
                        )
                    ):
                        record_field = "task_record_ref" if result.get("task_record_ref") else "task_record_path"
                        submission_record_path = str(result[record_field])
                        current = latest_task(hydrated)
                        submitted_jobs = result.get("job_ids") or (
                            [str(result["job_id"])] if result.get("job_id") else []
                        )
                        if (
                            current is None
                            or current.get("calculation_id") != result.get("calculation_id")
                            or {str(value) for value in current.get("job_ids") or []}
                            != {str(value) for value in submitted_jobs}
                        ):
                            result["background_monitor_recording"] = {
                                "status": "skipped",
                                "reason": "task_context_changed_after_submit",
                            }
                        else:
                            monitor_event_result = {
                                "status": current.get("status", result.get("status")),
                                "job_ids": current.get("job_ids") or submitted_jobs,
                                "scheduler_terminal_confirmed": current.get(
                                    "scheduler_terminal_confirmed", False
                                ),
                                "submission_uncertain": current.get("submission_uncertain", False),
                                "input_identity": current.get("input_identity") or {},
                                "background_monitor": monitor_state,
                            }
                            try:
                                result["submission_" + record_field] = submission_record_path
                                result[record_field] = save_task_event(
                                    monitor_arguments,
                                    action=(
                                        "monitor_registered"
                                        if monitor_status
                                        in {"registered", "started", "already_registered"}
                                        else "monitor_registration_" + str(monitor_status)
                                    ),
                                    result=monitor_event_result,
                                    expected_record=current,
                                    expected_event_id=current.get("event_id"),
                                )
                                result["background_monitor_recording"] = {"status": "saved"}
                            except (ValueError, OSError) as exc:
                                result[record_field] = submission_record_path
                                result["background_monitor_recording"] = {
                                    "status": "failed",
                                    "reason": str(exc),
                                }
                except Exception as exc:
                    result["background_monitor"] = {
                        "status": "failed",
                        "reason": f"registration_error:{type(exc).__name__}",
                    }
        if record:
            result["context_restored"] = True
        if execute and result.get("task_record_ref"):
            try:
                from chem_compute_ops.project_layout import update_overview

                update_overview(hydrated)
            except (ValueError, OSError) as exc:
                result["overview_update_error"] = type(exc).__name__ + ":" + str(exc)
        return finish(hydrated, result)

    return tracked



def _record_workbench_projection(arguments: JsonDict, *, action: str, result: JsonDict) -> JsonDict:
    from chem_compute_ops.project_task_store import read_task_authority

    output = dict(result)
    project_root = arguments.get("project_root")
    task_id = arguments.get("task_id") or arguments.get("task")
    engine = arguments.get("engine")
    if not all(
        isinstance(value, str) and value.strip() for value in (project_root, task_id, engine)
    ):
        return output
    try:
        from chem_compute_ops.workbench_projection import record_project_operation_result

        projection_result = dict(output)
        if type(output.get("task_event_recorded_at_ns")) is int:
            authority = read_task_authority(arguments)
            latest = authority["payload"] if authority else {}
            if latest.get("event_recorded_at_ns", 0) > output["task_event_recorded_at_ns"]:
                projection_result.update(
                    current_calculation_id=latest.get("calculation_id"),
                    current_event_recorded_at_ns=latest["event_recorded_at_ns"],
                    current_status=latest.get("status"),
                )
        record_project_operation_result(
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            action=action,
            result=projection_result,
        )
    except Exception as exc:
        error = str(exc)
        output["workbench_projection_error"] = (
            error if re.fullmatch(r"[a-z0-9_]+", error) else "projection_write_failed"
        )
    else:
        output["workbench_projection_updated"] = True
    return output

