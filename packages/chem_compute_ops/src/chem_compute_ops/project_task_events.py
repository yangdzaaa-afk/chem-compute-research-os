"""Task event reduction and persistence within the existing task lock."""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from contextlib import suppress
from copy import deepcopy
from pathlib import Path

from chem_compute_core.runtime_support import JsonDict

from chem_compute_ops.output_identity import safe_file_identity
from chem_compute_ops.task_record_storage import (
    meaningful_task_change,
    stored_result,
    task_event,
    task_record_ref,
)


def _save_task_event_locked(arguments: JsonDict, *, action: str, result: JsonDict) -> str:
    from chem_compute_ops.project_task_store import (
        _AUTHORITY_QUALIFICATION_CEILINGS,
        CONTEXT_FIELDS,
        TASK_AUTHORITY_SCHEMA,
        _assessment_matches_record,
        _assessment_summary,
        _calculation_id,
        _canonical_task_stage,
        _completed_mlip_batch,
        _mlip_request_fields,
        _observed_task_stage,
        _persist_task_authority,
        _record_input_revision,
        _request_digest,
        _result_failure_diagnosis,
        _safe_authority_messages,
        _safe_background_monitor,
        _safe_failure_diagnosis,
        _safe_task_intent,
        _submission_prepare_request_identity,
        _submission_request_arguments,
        _task_stage_rank,
        latest_task,
        read_task_authority,
        task_directory,
        task_integrations,
    )

    directory, project = task_directory(arguments)
    directory.mkdir(parents=True, exist_ok=True)
    previous = latest_task(arguments) or {}
    returned_result = result
    result = stored_result(result)
    if "failure_diagnosis" in result:
        result["failure_diagnosis"] = _safe_failure_diagnosis(
            result["failure_diagnosis"], job_ids=result.get("job_ids") or previous.get("job_ids", [])
        )
    if isinstance(result.get("details"), dict) and "failure_diagnosis" in result["details"]:
        result["details"]["failure_diagnosis"] = _safe_failure_diagnosis(
            result["details"]["failure_diagnosis"],
            job_ids=result.get("job_ids") or previous.get("job_ids", []),
        )
    prepared_inputs = (action == "prepare" and not result.get("blockers")) or (
        action == "submit"
        and (result.get("prepare_stages") or {}).get("readback_verified") is True
        and (
            result.get("preparation_plan")
            or (
                arguments.get("engine") == "gaussian"
                and result.get("input_file")
                and (result.get("input_identity") or {}).get(result["input_file"])
            )
        )
    )
    request = _submission_request_arguments(arguments) if action == "submit" else arguments
    context = {
        **previous.get("context", {}),
        **{key: request[key] for key in CONTEXT_FIELDS if request.get(key) is not None},
    }
    if previous.get("preparation_plan") and (
        action == "submit_intent"
        or (action == "prepare" and result.get("blockers"))
        or (
            action == "submit"
            and not prepared_inputs
            and result.get("status") in {"block", "blocked", "denied"}
            and not (result.get("job_id") or result.get("job_ids") or result.get("submission_uncertain"))
        )
    ):
        # Rejected overrides do not replace the last reviewed submission context.
        context = dict(previous["context"])
    if previous.get("context", {}).get("backend") and action not in {
        "submit_intent",
        "recover_inputs",
    }:
        context["backend"] = previous["context"]["backend"]
    if action == "prepare" or prepared_inputs:
        for key in ("input_file", "engine", "backend"):
            if result.get(key):
                context[key] = result[key]
    if result.get("workdir"):
        context["workdir"] = result["workdir"]
    job_ids = result.get("job_ids") or (
        [str(result["job_id"])] if result.get("job_id") else previous.get("job_ids", [])
    )
    identity = deepcopy(result.get("input_identity") or previous.get("input_identity", {}))
    # Copy trusted engine snapshots into the durable task record directory.
    for name, details in identity.items():
        snapshot = details.get("snapshot_path")
        digest = str(details.get("sha256") or "")
        if not snapshot or Path(name).name != name or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
            continue
        source = Path(snapshot)
        if source.is_file() and not source.is_symlink() and source.stat().st_size <= 128_000_000:
            with source.open("rb") as handle:
                actual = hashlib.file_digest(handle, "sha256").hexdigest()
            if actual != digest:
                raise ValueError("input_snapshot_identity_mismatch")
            destination = directory / "inputs" / digest / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not destination.exists():
                from chem_compute_core.file_output import write_new_bytes

                with suppress(FileExistsError):
                    write_new_bytes(destination, source.read_bytes())
            with destination.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                    raise ValueError("retained_input_identity_mismatch")
            details["snapshot_path"] = str(destination)
    record = {
        "version": "chem.compute.daily-task.v1",
        "authority_schema": TASK_AUTHORITY_SCHEMA,
        "project_root": str(project),
        "project_root_sha256": hashlib.sha256(str(project).encode("utf-8")).hexdigest(),
        "task_id": str(arguments.get("task_id") or arguments.get("task")),
        "event_id": uuid.uuid4().hex,
        "recorded_at_ns": max(time.time_ns(), int(previous.get("recorded_at_ns") or 0) + 1),
        "action": action,
        "status": result.get("status", "unknown"),
        "context": context,
        "job_ids": job_ids,
        "scheduler_terminal_confirmed": bool(
            result.get(
                "scheduler_terminal_confirmed", previous.get("scheduler_terminal_confirmed", False)
            )
        ),
        "submission_uncertain": bool(
            result.get("submission_uncertain", previous.get("submission_uncertain", False))
        ),
        "input_identity": identity,
    }
    for key in ("operation_results", "supplements", "last_observation", "last_queried_at_ns"):
        if key in previous:
            record[key] = deepcopy(previous[key])
    for key in ("source_input_identity", "check_id", "scheduler_identity", "scheduler_resources"):
        if key in result:
            record[key] = deepcopy(result[key])
        elif key in previous:
            record[key] = deepcopy(previous[key])
    record["blockers"] = _safe_authority_messages(result.get("blockers"))
    record["warnings"] = _safe_authority_messages(result.get("warnings"))
    record["next_actions"] = _safe_authority_messages(result.get("next_actions"))
    record["qualification_ceiling"] = (
        result.get("qualification_ceiling")
        if result.get("qualification_ceiling") in _AUTHORITY_QUALIFICATION_CEILINGS
        else "not_qualified"
    )
    record["scientific_qualification_passed"] = result.get("scientific_qualification_passed") is True
    record["publication_ready"] = result.get("publication_ready") is True
    record["failure_diagnosis"] = _safe_failure_diagnosis(
        _result_failure_diagnosis(result), job_ids=job_ids
    )
    thread_id = task_integrations().thread_identity() or previous.get("codex_thread_id")
    if thread_id:
        record["codex_thread_id"] = thread_id
    intent = _safe_task_intent(arguments.get("task_intent"))
    if not intent:
        intent = _safe_task_intent(previous.get("task_intent"))
    if intent:
        record["task_intent"] = intent
    if prepared_inputs and result.get("preparation_plan"):
        plan = result["preparation_plan"]
        record["preparation_plan"] = deepcopy(plan)
        if "authorized_nodes" in plan:
            context["authorized_nodes"] = list(plan["authorized_nodes"])
    elif (action != "prepare" or record["blockers"]) and previous.get("preparation_plan"):
        record["preparation_plan"] = previous["preparation_plan"]
    if prepared_inputs and result.get("model_identity"):
        record["model_identity"] = deepcopy(result["model_identity"])
    elif (action != "prepare" or record["blockers"]) and previous.get("model_identity"):
        record["model_identity"] = previous["model_identity"]
    refresh_local_inputs = action == "recover_inputs" or (
        action == "submit_intent" and not previous.get("preparation_plan")
    ) or (
        prepared_inputs
        and bool(result.get("preparation_plan"))
    )
    workdir = Path(context.get("workdir") or project / record["task_id"]).resolve()
    if workdir.is_relative_to(project):
        for name in (
            "INCAR",
            "KPOINTS",
            "POSCAR",
            "POTCAR",
            str(context.get("input_file") or "input.gjf"),
        ):
            path = workdir / name
            if (
                path.resolve().is_relative_to(workdir)
                and path.is_file()
                and not path.is_symlink()
                and (
                    (refresh_local_inputs and name not in (result.get("input_identity") or {}))
                    or name not in record["input_identity"]
                )
            ):
                before = path.stat()
                with path.open("rb") as handle:
                    digest = hashlib.file_digest(handle, "sha256").hexdigest()
                if path.stat().st_mtime_ns != before.st_mtime_ns:
                    raise ValueError("input_changed_during_identity_capture")
                record["input_identity"][name] = {
                    "sha256": digest,
                    "bytes": before.st_size,
                    **(
                        {"text": path.read_text(encoding="utf-8", errors="replace")}
                        if name == "INCAR" and before.st_size <= 1_000_000
                        else {}
                    ),
                }
    bundle = (result.get("prepare_stages") or {}).get("local_bundle_dir")
    if prepared_inputs and bundle:
        record["prepared_local_bundle_dir"] = bundle
    elif previous.get("prepared_local_bundle_dir"):
        record["prepared_local_bundle_dir"] = previous["prepared_local_bundle_dir"]
    if action == "submit":
        request_identity = _submission_prepare_request_identity(arguments, record)
        if request_identity:
            record["submission_prepare_request_sha256"] = request_identity
    elif previous.get("submission_prepare_request_sha256"):
        record["submission_prepare_request_sha256"] = previous["submission_prepare_request_sha256"]
    if action == "submit" and _completed_mlip_batch(result, context):
        fields = _mlip_request_fields(arguments)
        record["mlip_batch"] = {
            "request_sha256": _request_digest(fields),
            "request_fields": fields,
            "result_summary": deepcopy(result["result_summary"]),
        }
    elif previous.get("mlip_batch"):
        record["mlip_batch"] = deepcopy(previous["mlip_batch"])
    if previous.get("calculation_origin"):
        record["calculation_origin"] = deepcopy(previous["calculation_origin"])
    if result.get("lineage") or previous.get("lineage"):
        record["lineage"] = deepcopy(result.get("lineage") or previous["lineage"])
    record["calculation_id"] = _calculation_id(record)
    from chem_compute_ops.retained_collection import retain_vasp_collection

    retained = retain_vasp_collection(
        record,
        previous,
        action,
        result,
        project,
        execution_mode=arguments.get("execution_mode"),
    )
    if retained is not None:
        record["retained_vasp_collection"] = retained
    same_calculation = record["calculation_id"] == _calculation_id(previous)
    if (
        same_calculation
        and previous.get("scheduler_terminal_confirmed") is True
        and action
        in {
            "status",
            "reconcile",
            "record_ssh_fallback",
            "collect",
            "analyze",
            "assess",
            "monitor_registered",
            "monitor_registration_failed",
        }
    ):
        # A later read of the same scheduler allocation cannot revoke an
        # already confirmed terminal observation. A new submission changes
        # the calculation identity through its job id and may start fresh.
        record["scheduler_terminal_confirmed"] = True
    if action == "record_ssh_fallback":
        record["ssh_fallback_execution"] = deepcopy(result["ssh_fallback_execution"])
    elif same_calculation and previous.get("ssh_fallback_execution"):
        record["ssh_fallback_execution"] = previous["ssh_fallback_execution"]
    historical_job = result.get("job_identity") if action == "adopt" else None
    if historical_job is None and same_calculation:
        historical_job = previous.get("historical_job")
    if historical_job is not None:
        record["historical_job"] = historical_job
    background_monitor = _safe_background_monitor(result.get("background_monitor"))
    if background_monitor is None and same_calculation:
        background_monitor = _safe_background_monitor(previous.get("background_monitor"))
    if background_monitor is not None:
        record["background_monitor"] = background_monitor
    record["output_identity"] = safe_file_identity(
        result.get("output_identity")
        if "output_identity" in result
        else previous.get("output_identity")
        if same_calculation and action != "analyze"
        else {}
    )
    for key in ("output_origin", "parser_contract", "analysis_id"):
        record[key] = result.get(
            key, previous.get(key) if same_calculation and action != "analyze" else None
        )
    # Analysis inputs are separate from simulation inputs: importing a trajectory
    # cannot create or change the identity of a purported simulation.
    for key in ("analysis_input_identity", "parser_parameters"):
        value = result.get(
            key, previous.get(key, {}) if same_calculation and action != "analyze" else {}
        )
        record[key] = (
            safe_file_identity(value) if key == "analysis_input_identity" else deepcopy(value)
        )
    if (
        (
            action == "analyze"
            or (action == "status" and result.get("intermediate_observation") is True)
        )
        and result.get("output_identity")
        and result.get("parser_contract")
    ):
        binding = {
            "schema": "chem.compute.analysis-identity.v1",
            "project": record["project_root_sha256"],
            "task": record["task_id"],
            "calculation": record["calculation_id"],
            "outputs": record["output_identity"],
            **(
                {"analysis_inputs": record["analysis_input_identity"]}
                if record["analysis_input_identity"]
                else {}
            ),
            "origin": record["output_origin"],
            "parser": record["parser_contract"],
            "options": record["parser_parameters"],
        }
        record["analysis_id"] = (
            "analysis."
            + hashlib.sha256(
                json.dumps(binding, sort_keys=True, ensure_ascii=True, allow_nan=False).encode()
            ).hexdigest()
        )
    elif (
        action in {"collect", "analyze"} or "intermediate_observation_status" in result
    ) and "output_identity" in result:
        # Collected bytes without a successful parser cannot inherit an older analysis.
        record["analysis_id"] = None
    previous_stage = _canonical_task_stage(
        previous.get("lifecycle_stage") or _observed_task_stage(previous, {})
    )
    if same_calculation and _assessment_matches_record(record, previous.get("assessment")):
        record["assessment"] = deepcopy(previous.get("assessment"))
    else:
        record["assessment"] = None
    assessment = _assessment_summary(record)
    if assessment is not None:
        record["assessment"] = assessment
    persisted_assessment = record.get("assessment")
    record["qualification_ceiling"] = (
        persisted_assessment.get("qualification_ceiling")
        if isinstance(persisted_assessment, dict)
        and persisted_assessment.get("qualification_ceiling")
        in _AUTHORITY_QUALIFICATION_CEILINGS
        else "not_qualified"
    )
    record["scientific_qualification_passed"] = bool(
        persisted_assessment.get("scientific_qualification_passed")
        if isinstance(persisted_assessment, dict)
        else False
    )
    record["publication_ready"] = bool(
        persisted_assessment.get("publication_ready")
        if isinstance(persisted_assessment, dict)
        else False
    )
    stage = _observed_task_stage(record, result)
    if (
        same_calculation
        and (
            (
                stage in {"planned", "submitted", "running"}
                and previous_stage in {"completed", "failed", "timeout", "cancelled"}
                and previous.get("scheduler_terminal_confirmed") is True
            )
            or (
                stage in {"planned", "submitted", "running"}
                and _task_stage_rank(previous_stage) >= 0
                and _task_stage_rank(previous_stage) > _task_stage_rank(stage)
            )
            or previous_stage == "scientifically_qualified"
        )
    ):
        stage = previous_stage
    record["lifecycle_stage"] = stage
    if action == "supplement":
        record["supplements"] = {
            **previous.get("supplements", {}),
            record["event_id"]: {
                "recorded_at_ns": record["recorded_at_ns"],
                "note": result["note"],
                "evidence_refs": result.get("evidence_refs", []),
                "codex_thread_id": thread_id,
            },
        }
    _record_input_revision(record, previous, arguments.get("input_revision_reason"))
    meaningful = meaningful_task_change(previous, record, result)
    if action in {"status", "reconcile"}:
        record["last_queried_at_ns"] = time.time_ns()
        record["last_observation"] = deepcopy(result)
    else:
        record["operation_results"] = {
            **previous.get("operation_results", {}), action: deepcopy({
                key: value for key, value in result.items()
                if not key.startswith("_") and key not in {"task_card", "preparation_plan", "input_identity"}
            }),
        }
    if not meaningful:
        for key in ("event_id", "recorded_at_ns", "action"):
            record[key] = previous[key]
        if record.get("status") in {"block", "blocked", "denied"}:
            record["repeat_count"] = int(previous.get("repeat_count") or 1) + 1
            record["last_repeated_at_ns"] = time.time_ns()
    # The first database event is self-contained even when upgrading a legacy task.
    old = previous if (read_task_authority(arguments) or {}).get("payload", {}).get("record") else {}
    authority_receipt = _persist_task_authority(
        arguments, record, retain_history=meaningful,
        history_payload=task_event(record, old) if meaningful else None,
    )
    if authority_receipt.get("catalog_warning"):
        warnings = returned_result.get("warnings")
        if not isinstance(warnings, list):
            if isinstance(warnings, tuple):
                warnings = list(warnings)
            else:
                warnings = [] if warnings is None else [warnings]
            returned_result["warnings"] = warnings
        warnings.append(authority_receipt["catalog_warning"])
    return task_record_ref(record)

