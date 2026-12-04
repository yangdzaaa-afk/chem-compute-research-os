"""MCP result envelopes and compact receipt serialization."""
from __future__ import annotations

import json
import uuid

from chem_compute_core.stage_response import stage_response_from_payload
from chem_mcp_shared import JsonDict
from mcp_profiles import PROJECT_FACADE_CONTRACT_VERSION as PROJECT_FACADE_CONTRACT_VERSION

from mcp import types as mcp_types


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


def _daily_vasp_submission_receipt(submission: JsonDict) -> JsonDict:
    inputs = submission.get("input_set") or {}
    structure = inputs.get("structure") or {}
    authorization = submission.get("authorization") or {}
    receipt = {
        key: submission[key]
        for key in (
            "status", "blockers", "warnings", "can_submit", "target", "workdir",
            "task_family", "job_id", "job_name", "selected_nodes", "eligible_nodes",
            "authorized_nodes",
            "selected_partition", "resources", "partition_limits", "input_identity",
            "submission_attempted", "submission_performed", "retry_permitted",
            "recording_error", "reviewed_slurm_script_sha256",
            "script_sha256", "resource_plan_sha256", "input_sha256", "launcher",
            "module", "executable", "lease_scope_sha256",
            "adsorption_scientific_review",
        )
        if key in submission
    }
    if structure:
        receipt["structure"] = {
            key: structure[key]
            for key in (
                "symbols", "elements", "counts", "atom_count", "num_atoms", "selective_dynamics",
                "selective_dynamics_policy", "problems",
            )
            if key in structure
        }
        flags = structure.get("selective_flags")
        if isinstance(flags, list) and flags and structure.get("selective_flags_ok"):
            receipt["structure"]["fixed_atom_count"] = sum(not any(row) for row in flags)
    if authorization:
        receipt["authorization"] = {
            key: authorization[key] for key in ("status", "lease_id", "blockers")
            if key in authorization
        }
    if submission.get("jobsub"):
        receipt["jobsub"] = {
            key: submission["jobsub"][key]
            for key in ("profile", "generation_argv", "script_filename", "sbatch_options", "generated_files")
            if key in submission["jobsub"]
        }
    if submission.get("adsorption_centering"):
        normalization = submission["adsorption_centering"]
        receipt["adsorption_centering"] = {
            key: value for key, value in normalization.items()
            if key not in {"files", "original_periodic_representation"}
        }
        receipt["adsorption_centering"]["files"] = {
            name: {key: value for key, value in change.items() if key != "content"}
            for name, change in normalization["files"].items()
        }
    return receipt


def _daily_project_receipt(payload: JsonDict) -> JsonDict:
    if payload.get("contract_version") != PROJECT_FACADE_CONTRACT_VERSION or payload.get(
        "execution_mode"
    ) not in {"assist", "reproducible"}:
        return dict(payload)
    status = payload.get("status")
    if payload.get("action") == "submit":
        reused = payload.get("submission_reused") is True
        if payload.get("job_id") and (status in {"submitted", "already_running"} or reused):
            receipt = {key: payload[key] for key in ("status", "task_id", "job_id")}
            if reused and status != "already_running":
                receipt["submission_reused"] = True
            monitor = payload.get("background_monitor")
            if isinstance(monitor, dict) and (monitor.get("status") or monitor.get("monitor_id")):
                receipt["background_monitor"] = {
                    key: monitor[key] for key in ("status", "monitor_id") if key in monitor
                }
                reason = monitor.get("reason")
                if monitor.get("status") in {"failed", "skipped"} and isinstance(reason, str):
                    receipt["background_monitor"]["reason"] = reason.split("\n", 1)[0][:160]
            return receipt
        if payload.get("engine") == "ml" and (
            (payload.get("execution_performed") and status in {"ok", "completed"})
            or (reused and status == "completed" and isinstance(payload.get("result_summary"), dict))
        ):
            receipt = {
                key: payload[key]
                for key in ("status", "task_id", "result_summary")
                if key in payload
            }
            if reused:
                receipt["submission_reused"] = True
            return receipt
    if payload.get("parse_requested") is True and status == "ok":
        return _project_collect_parse_receipt(payload)
    return dict(payload)


def mcp_success_call_result(
    payload: JsonDict, *, full_receipt: bool = False
) -> mcp_types.CallToolResult:
    structured_content = dict(payload) if full_receipt else _daily_project_receipt(payload)
    if not full_receipt and payload.get("contract_version") == "chem.mcp.invocation.v1":
        result = payload.get("result")
        if isinstance(result, dict):
            structured_content["result"] = _daily_project_receipt(result)
    if (
        not full_receipt
        and structured_content.get("contract_version") == PROJECT_FACADE_CONTRACT_VERSION
        and payload.get("engine") == "vasp"
        and payload.get("execution_mode") == "assist"
    ):
        details = payload.get("details") or {}
        if payload.get("action") == "submit" and isinstance(details.get("submission"), dict):
            structured_content["details"] = {
                **details, "submission": _daily_vasp_submission_receipt(details["submission"]),
            }
        if payload.get("action") == "status" and details:
            structured_content["details"] = _daily_vasp_status_receipt(details)
        stages = payload.get("prepare_stages")
        if payload.get("action") == "prepare" and isinstance(stages, dict):
            summary = {
                key: stages[key]
                for key in (
                    "local_bundle_dir", "remote_workdir", "readback_verified", "candidate_source",
                    "local_potcar_source", "remote_potcar_source", "local_potcar_identity",
                    "resource_plan",
                )
                if key in stages
            }
            for key in ("remote_staging", "remote_potcar_generation", "local_generation", "local_check"):
                stage = stages.get(key)
                if isinstance(stage, dict):
                    summary[key] = {
                        field: stage[field]
                        for field in (
                            "status", "blockers", "problems", "readback_verified",
                            "files_written", "reused_existing_inputs", "selective_dynamics_policy",
                            "incar_template_version",
                            "potcar_sha256", "potential_family", "potential_mapping",
                        )
                        if field in stage
                    }
            if isinstance(stages.get("submission_preflight"), dict):
                summary["submission_preflight"] = _daily_vasp_submission_receipt(
                    stages["submission_preflight"]
                )
            structured_content["prepare_stages"] = summary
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


def _daily_vasp_status_receipt(details: JsonDict) -> JsonDict:
    summary = {
        key: value for key, value in details.items()
        if key not in {"scheduler", "monitor_snapshot", "progress"}
    }
    progress = details.get("progress")
    if isinstance(progress, dict):
        observed = progress.get("result")
        observed = observed if isinstance(observed, dict) else progress
        summary["progress"] = {
            key: observed[key] for key in (
                "status", "snapshot_id", "ionic_steps", "electronic_steps", "blockers",
            ) if key in observed
        }
        tasks = observed.get("tasks")
        if isinstance(tasks, list):
            summary["progress"]["tasks"] = [
                {
                    key: task[key] for key in (
                        "workdir", "status", "path_status", "progress", "fatal_markers",
                        "warning_classes", "error",
                    ) if key in task
                }
                for task in tasks if isinstance(task, dict)
            ]
    return summary


def stage_response_projection(payload: object) -> JsonDict:
    """Attach the shared conservative stage fields to an MCP payload."""
    return stage_response_from_payload(payload)


def _project_collect_parse_receipt(payload: JsonDict) -> JsonDict:
    receipt = {
        key: payload[key]
        for key in (
            "contract_version", "action", "status", "engine", "task_id", "execution_mode",
            "run_id", "execute_requested", "execution_allowed", "execution_performed",
            "parse_requested", "scientific_warnings", "can_promote_to_success",
            "output_collected", "output_parsed",
        )
        if key in payload
    }
    collection = payload.get("vasp_collection") or payload.get("gaussian_collection")
    if isinstance(collection, dict):
        receipt["collection"] = {
            "status": collection.get("collection_status"),
            "artifact_count": len(collection.get("artifacts") or []),
            "local_dir": collection.get("local_dir"),
        }
    analysis = payload.get("analysis_result")
    if isinstance(analysis, dict):
        receipt["analysis_result"] = {
            key: analysis[key]
            for key in (
                "status", "parser_status", "energy_ev", "max_force_ev_per_ang",
                "normal_termination", "error_termination", "last_scf_energy_hartree",
                "imaginary_frequency_count", "failure_class",
            )
            if key in analysis
        }
        convergence = analysis.get("convergence")
        if isinstance(convergence, dict) and "status" in convergence:
            receipt["analysis_result"]["convergence"] = convergence["status"]
        images = analysis.get("images")
        if isinstance(images, list):
            receipt["analysis_result"]["image_count"] = len(images)
    return receipt
