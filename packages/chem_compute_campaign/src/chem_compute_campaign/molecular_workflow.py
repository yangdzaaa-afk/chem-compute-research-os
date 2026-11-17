"""Finite Gaussian and GROMACS handoffs through the existing project facade."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from pathlib import Path, PurePosixPath

from chem_compute_core.workflow_envelope import OutputRef, StageReceipt

from chem_compute_campaign.workflow_recipe_registry import (
    GAUSSIAN_LIFECYCLE_RECIPE_ID,
    MD_GROMACS_LIFECYCLE_RECIPE_ID,
    RecipeParameterSource,
    WorkflowRecipe,
    WorkflowRecipeStage,
    WorkflowStepAdapter,
    _base_receipt_values,
    _input_refs,
    _payload_sha256,
    _receipt_state,
    _result_blockers,
)

_COMMON = {
    "task_id", "task_family", "workdir", "target", "remote_root", "remote_workdir",
    "local_dir", "resources", "timeout_seconds", "project_lease_path", "lease_id",
    "module", "executable", "artifact_names",
}
_GAUSSIAN = {"input_file", "input_bundle_arguments", "scientific_spec", "structure_path"}
_MD = {"tpr_path", "deffnm", "job_name", "analysis_kind", "analysis_selection",
       "analysis_output_name", "analysis_source_path", "analysis_dir"}
_TOOL_FIELDS = {
    "prepare": _COMMON - {"artifact_names", "local_dir"} | _GAUSSIAN | {"tpr_path", "deffnm", "job_name"},
    "submit": _COMMON - {"local_dir"} | {"input_file", "tpr_path", "deffnm", "job_name"},
    "monitor": {"task_id", "workdir", "target", "remote_workdir", "timeout_seconds",
                "tpr_path", "deffnm", "job_name", "module", "executable"},
    "collect": _COMMON - {"remote_root"} | {"tpr_path", "deffnm", "job_name"},
    "parse": _COMMON - {"remote_root"} | _MD - {"deffnm", "job_name", "analysis_dir"},
}
_STAGES = (
    ("prepare", "chem_compute_project_prepare", "prepare", "remote_write", None, None),
    ("submit", "chem_compute_project_submit", "submit", "remote_write", "prepare", "prepared_input"),
    ("monitor", "chem_compute_project_status", "monitor", "read_only", "submit", "scheduler_job"),
    ("collect", "chem_compute_project_collect", "collect", "local_write", "monitor", "scheduler_observation"),
    ("parse", "chem_compute_project_analyze", "analyze", "process_execution", "collect", "collected_output"),
    ("qualify", "chem_compute_real_run_qualify", "qualify", "read_only", "parse", "parsed_output"),
)


def registered_molecular_workflows():
    recipes, adapters = [], []
    for recipe_id in (GAUSSIAN_LIFECYCLE_RECIPE_ID, MD_GROMACS_LIFECYCLE_RECIPE_ID):
        backend = "project." + recipe_id
        stages = []
        for stage, tool, kind, effect, previous, argument in _STAGES:
            sources = {name: RecipeParameterSource(source="recipe_input", input_name=name)
                       for name in ("request", "submit_authorized", "qualification_arguments")}
            if previous:
                sources[argument] = RecipeParameterSource(
                    source="output_ref", predecessor_stage=previous, output_index=0
                )
            if stage == "submit":
                sources["expected_input_identity"] = RecipeParameterSource(
                    source="receipt_field", predecessor_stage="prepare", receipt_field="input_identity"
                )
            parents = ("parse", "collect") if stage == "qualify" else ((previous,) if previous else ())
            spec = WorkflowRecipeStage(
                stage_id=stage, tool_name=tool, backend=backend, stage_kind=kind,
                depends_on=parents, side_effect_level=effect,
                argument_sources=sources,
            )
            stages.append(spec)
            adapters.append(WorkflowStepAdapter(tool, backend, _advance))
        recipes.append(WorkflowRecipe(
            recipe_id=recipe_id,
            input_names=("request", "submit_authorized", "qualification_arguments"),
            stages=tuple(stages),
        ))
    return tuple(recipes), tuple(adapters)


def _engine(invocation):
    return "gaussian" if invocation.recipe_id == GAUSSIAN_LIFECYCLE_RECIPE_ID else "md"


def _request(invocation):
    request = invocation.arguments.get("request")
    engine = _engine(invocation)
    if not isinstance(request, Mapping) or set(request) - (_COMMON | (_GAUSSIAN if engine == "gaussian" else _MD)):
        raise ValueError("workflow_molecular_request_invalid")
    request = dict(request)
    for key in ("task_id", "task_family", "workdir", "target", "remote_root", "remote_workdir", "local_dir"):
        if not isinstance(request.get(key), str) or not request[key].strip():
            raise ValueError("workflow_molecular_context_required:" + key)
    root = Path(invocation.project_root or "")
    for key in ("workdir", "local_dir", *(('analysis_dir',) if engine == "md" else ())):
        path = Path(str(request.get(key) or ""))
        if not root.is_absolute() or not path.is_absolute() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("workflow_molecular_local_path_invalid:" + key)
    name = request.get("input_file" if engine == "gaussian" else "tpr_path")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name):
        raise ValueError("workflow_molecular_input_basename_required")
    names = request.get("artifact_names")
    if (not isinstance(names, list) or not names or len(set(names)) != len(names)
        or any(not isinstance(n, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", n) for n in names)):
        raise ValueError("workflow_molecular_artifact_names_required")
    if engine == "gaussian" and names != [Path(name).stem + ".log"]:
        raise ValueError("workflow_gaussian_expected_log_required")
    if engine == "md":
        if request.get("analysis_kind") != "energy":
            raise ValueError("workflow_gromacs_recipe_energy_analysis_required")
        source = request.get("analysis_source_path")
        if source not in names or not source.endswith(".edr"):
            raise ValueError("workflow_gromacs_collected_energy_source_required")
        if Path(request["analysis_dir"]).resolve() == Path(request["local_dir"]).resolve():
            raise ValueError("workflow_gromacs_analysis_directory_must_be_distinct")
    return request


def _context(request):
    return {key: request[key] for key in ("task_id", "target", "remote_workdir")}


def _ref(invocation, prefix, payload, media="application/json"):
    return OutputRef(
        workflow_id=invocation.workflow_id, recipe_id=invocation.recipe_id,
        stage_id=invocation.stage.stage_id, attempt_id=invocation.attempt_id,
        ref_id=prefix, sha256=_payload_sha256(payload), media_type=media,
    )


def _prior(invocation, argument, prefix):
    refs = _input_refs(invocation)
    supplied = OutputRef.model_validate(invocation.arguments[argument])
    if not refs or supplied != refs[0] or not supplied.ref_id.startswith(prefix):
        raise ValueError("workflow_molecular_handoff_mismatch")
    return supplied


def _identity(value):
    if not isinstance(value, Mapping) or not value:
        raise ValueError("workflow_molecular_input_identity_missing")
    result = {}
    for name, item in value.items():
        if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name)
            or not isinstance(item, Mapping) or not re.fullmatch(r"[a-f0-9]{64}", str(item.get("sha256") or ""))):
            raise ValueError("workflow_molecular_input_identity_invalid")
        result[name] = {"sha256": item["sha256"]}
    return result


def _receipt(invocation, state="completed", blockers=(), **facts):
    return StageReceipt(
        **_base_receipt_values(invocation, state=state, blockers=blockers, backend="remote"),
        qualification_ceiling="engineering_validation", **facts,
    )


def _advance(invocation, invoke_tool):
    called = False

    def observed(tool, arguments):
        nonlocal called
        called = True
        return invoke_tool(tool, arguments)

    try:
        return _advance_checked(invocation, observed)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        if called:
            # Retain the existing durable failure/uncertainty diagnostics after
            # any attempted tool call; never erase a possible remote side effect.
            raise
        return _receipt(invocation, "blocked", (" ".join(str(exc).split())[:600] or type(exc).__name__,))


def _advance_checked(invocation, invoke_tool):
    request = _request(invocation)
    engine, stage = _engine(invocation), invocation.stage.stage_id
    arguments = {key: value for key, value in request.items()
                 if key in _TOOL_FIELDS.get(stage, set())}
    arguments.update(project_root=invocation.project_root, engine=engine, backend="remote", execute=True)
    if stage == "prepare":
        result = invoke_tool(invocation.stage.tool_name, arguments)
        if result.get("blockers") or result.get("execution_allowed") is not True:
            return _receipt(invocation, "blocked", _result_blockers(result, "workflow_molecular_prepare_blocked"),
                            execution_requested=True, execution_performed=bool(result.get("execution_performed")))
        identity = _identity(result.get("input_identity"))
        name = request["input_file" if engine == "gaussian" else "tpr_path"]
        if set(identity) != {name}:
            raise ValueError("workflow_molecular_prepared_input_name_mismatch")
        output = _ref(invocation, "molecular-prepared-input:" + engine,
                      {**_context(request), "identity": identity})
        return _receipt(invocation, output_refs=(output,), input_identity=identity,
                        execution_requested=True, execution_performed=bool(result.get("execution_performed")),
                        files_written=engine == "gaussian" and bool(result.get("execution_performed")),
                        output_collected=True, integrity_passed=True)
    if stage == "submit":
        prior = _prior(invocation, "prepared_input", "molecular-prepared-input:" + engine)
        identity = _identity(invocation.arguments["expected_input_identity"])
        if prior.sha256 != _payload_sha256({**_context(request), "identity": identity}):
            raise ValueError("workflow_molecular_prepared_context_mismatch")
        if invocation.arguments.get("submit_authorized") is not True:
            raise ValueError("workflow_molecular_submit_authorization_required")
        arguments["expected_input_identity"] = identity
        result = invoke_tool(invocation.stage.tool_name, arguments)
        submission = (result.get("details") or {}).get("submission") or {}
        job = str(result.get("job_id") or submission.get("job_id") or "")
        if (result.get("submit_executed") is not True and submission.get("submission_performed") is not True) or not re.fullmatch(r"[0-9]+", job):
            return _receipt(invocation, "blocked", _result_blockers(result, "workflow_molecular_submission_unconfirmed_do_not_resubmit"),
                            execution_requested=True, execution_performed=bool(result.get("execution_performed") or submission.get("submission_attempted")))
        output = _ref(invocation, "scheduler-job:" + job, {**_context(request), "job_id": job},
                      "application/vnd.chem-compute.scheduler-job+json")
        return _receipt(invocation, output_refs=(output,), scheduler_accepted=True,
                        execution_requested=True, execution_performed=True, legacy_run_id=job)
    if stage == "monitor":
        prior = _prior(invocation, "scheduler_job", "scheduler-job:")
        job = prior.ref_id.removeprefix("scheduler-job:")
        if prior.sha256 != _payload_sha256({**_context(request), "job_id": job}):
            raise ValueError("workflow_molecular_scheduler_context_mismatch")
        arguments["job_ids"] = [job]
        result = invoke_tool(invocation.stage.tool_name, arguments)
        details = result.get("details") or {}
        scheduler = result.get("scheduler") or details.get("scheduler") or {}
        ids = [str(v) for v in (result.get("job_id"), scheduler.get("job_id")) if v is not None]
        status = str((scheduler.get("status") if engine == "md" else result.get("status")) or "unknown").lower()
        complete = result.get("status_evidence_complete") is True or details.get("status_evidence_complete") is True
        if status in {"waiting", "pending"} and scheduler.get("observation_pending") is True:
            complete = True
        if not ids or any(v != job for v in ids) or not complete:
            raise ValueError("workflow_molecular_status_evidence_incomplete")
        if status in {"waiting", "pending", "running", "submitted"}:
            return _receipt(invocation, "waiting", continuation_token="scheduler-job:" + job,
                            pending_task_run_attempt=f"{request['task_id']}:{job}:{invocation.attempt_id}",
                            execution_requested=True, execution_performed=True)
        terminal = result.get("scheduler_terminal_confirmed") is True or details.get("scheduler_terminal_confirmed") is True
        if status not in {"completed", "failed", "cancelled"} or not terminal:
            raise ValueError("workflow_molecular_terminal_status_unconfirmed")
        if status != "completed":
            return _receipt(invocation, status, ("workflow_molecular_job_" + status,),
                            execution_requested=True, execution_performed=True, execution_completed=True)
        output = _ref(invocation, "scheduler-observation:" + job,
                      {"job": prior.model_dump(mode="json"), "observation": result},
                      "application/vnd.chem-compute.scheduler-observation+json")
        return _receipt(invocation, output_refs=(output,), execution_requested=True,
                        execution_performed=True, execution_completed=True)
    if stage == "collect":
        _prior(invocation, "scheduler_observation", "scheduler-observation:")
        # Analysis parameters belong to parse; collection only downloads declared outputs.
        result = invoke_tool(invocation.stage.tool_name, arguments)
        if _receipt_state(result) != "completed" or result.get("collect_executed") is not True:
            return _receipt(invocation, "blocked", _result_blockers(result, "workflow_molecular_collection_incomplete"),
                            execution_requested=True, execution_performed=bool(result.get("execution_performed")))
        refs = _collected_refs(invocation, request, result)
        return _receipt(invocation, output_refs=refs, execution_requested=True,
                        execution_performed=True, output_collected=True, integrity_passed=True)
    if stage == "parse":
        _prior(invocation, "collected_output", "artifact:")
        refs = _input_refs(invocation)
        _verify_files(request["local_dir"], refs)
        if engine == "gaussian":
            arguments = {"project_root": invocation.project_root, "task_id": request["task_id"],
                         "workdir": request["workdir"], "engine": engine, "backend": "local",
                         "execute": True, "log_path": str(Path(request["local_dir"]) / request["artifact_names"][0])}
        else:
            arguments["local_dir"] = request["analysis_dir"]
        result = invoke_tool(invocation.stage.tool_name, arguments)
        if _receipt_state(result) != "completed" or not result.get("output_identity"):
            return _receipt(invocation, "blocked", _result_blockers(result, "workflow_molecular_parse_incomplete"))
        if engine == "md":
            source = next(r for r in refs if r.ref_id == "artifact:" + request["analysis_source_path"])
            if (result.get("analysis_input_identity") or {}).get("source", {}).get("sha256") != source.sha256:
                raise ValueError("workflow_gromacs_analysis_source_identity_mismatch")
        else:
            _verify_files(request["local_dir"], refs)
            observed = result["output_identity"].get(request["artifact_names"][0], {})
            if observed.get("sha256") != refs[0].sha256:
                raise ValueError("workflow_gaussian_parser_identity_mismatch")
        output = _ref(invocation, "parsed-molecular-output:" + engine,
                      {"input_refs": [r.model_dump(mode="json") for r in refs], "result": result})
        return _receipt(invocation, output_refs=(output,), output_collected=True,
                        output_parsed=True, integrity_passed=True,
                        execution_requested=True, execution_performed=bool(result.get("execution_performed")))
    _prior(invocation, "parsed_output", "parsed-molecular-output:" + engine)
    _verify_files(request["local_dir"], tuple(ref for ref in _input_refs(invocation) if ref.stage_id == "collect"))
    gate = dict(invocation.arguments.get("qualification_arguments") or {})
    if engine == "gaussian":
        path = str(Path(request["local_dir"]) / request["artifact_names"][0])
        if "path" in gate and gate["path"] != path:
            raise ValueError("workflow_gaussian_qualification_path_mismatch")
        if "log_text" in gate:
            raise ValueError("workflow_gaussian_qualification_requires_collected_path")
        gate["path"] = path
    result = invoke_tool(invocation.stage.tool_name, {
        "engine": engine, "task_family": request["task_family"],
        "workdir": request["local_dir"], "gate_arguments": gate, "execute": True,
    })
    passed = str(result.get("status") or "").upper() in {"OK", "PASS", "PASSED"}
    output = _ref(invocation, "molecular-qualification-observation:" + engine, result)
    return _receipt(invocation, "completed" if passed else "blocked",
                    () if passed else _result_blockers(result, "workflow_molecular_qualification_not_established"),
                    output_refs=(output,), scientific_qualification_passed=False)


def _verify_files(directory, refs):
    for ref in refs:
        name = ref.ref_id.removeprefix("artifact:")
        if PurePosixPath(name).name != name:
            raise ValueError("workflow_molecular_artifact_name_invalid")
        path = Path(directory) / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("workflow_molecular_collected_hash_mismatch")
        with path.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != ref.sha256:
                raise ValueError("workflow_molecular_collected_hash_mismatch")


def _collected_refs(invocation, request, result):
    identity = _identity(result.get("output_identity"))
    if result.get("output_origin") != "collected" or set(identity) != set(request["artifact_names"]):
        raise ValueError("workflow_molecular_collection_identity_incomplete")
    refs = tuple(OutputRef(
        workflow_id=invocation.workflow_id, recipe_id=invocation.recipe_id,
        stage_id=invocation.stage.stage_id, attempt_id=invocation.attempt_id,
        ref_id="artifact:" + name, sha256=identity[name]["sha256"], media_type="application/octet-stream",
    ) for name in request["artifact_names"])
    _verify_files(request["local_dir"], refs)
    return refs
