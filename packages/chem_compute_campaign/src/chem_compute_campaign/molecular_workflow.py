"""Finite Gaussian and GROMACS handoffs through the existing project facade."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any, cast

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


def registered_molecular_workflows() -> Any:
    recipes, adapters = [], []
    for recipe_id in (GAUSSIAN_LIFECYCLE_RECIPE_ID, MD_GROMACS_LIFECYCLE_RECIPE_ID):
        backend = "project." + recipe_id
        stages = []
        for stage, tool, kind, effect, previous, argument in _STAGES:
            sources = {name: RecipeParameterSource(source="recipe_input", input_name=name)
                       for name in ("request", "submit_authorized", "qualification_arguments")}
            if previous and argument:
                sources[argument] = RecipeParameterSource(
                    source="output_ref", predecessor_stage=previous, output_index=0
                )
            if stage == "submit":
                sources["expected_input_identity"] = RecipeParameterSource(
                    source="receipt_field", predecessor_stage="prepare", receipt_field="input_identity"
                )
            if stage == "qualify" and recipe_id == MD_GROMACS_LIFECYCLE_RECIPE_ID:
                sources["analysis_summary"] = RecipeParameterSource(
                    source="receipt_field", predecessor_stage="parse", receipt_field="result_summary"
                )
            parents = ("parse", "collect") if stage == "qualify" else ((previous,) if previous else ())
            spec = WorkflowRecipeStage(
                stage_id=stage, tool_name=tool, backend=backend, stage_kind=kind,
                depends_on=parents, side_effect_level=cast(Any, effect),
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


def _engine(invocation: Any) -> Any:
    return "gaussian" if invocation.recipe_id == GAUSSIAN_LIFECYCLE_RECIPE_ID else "md"


def _request(invocation: Any) -> Any:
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
        if not isinstance(source, str) or source not in names or not source.endswith(".edr"):
            raise ValueError("workflow_gromacs_collected_energy_source_required")
        if Path(request["analysis_dir"]).resolve() == Path(request["local_dir"]).resolve():
            raise ValueError("workflow_gromacs_analysis_directory_must_be_distinct")
    return request


def _context(request: Any) -> Any:
    return {key: request[key] for key in ("task_id", "target", "remote_workdir")}


def _ref(invocation: Any, prefix: Any, payload: Any, media: Any="application/json") -> Any:
    return OutputRef(
        workflow_id=invocation.workflow_id, recipe_id=invocation.recipe_id,
        stage_id=invocation.stage.stage_id, attempt_id=invocation.attempt_id,
        ref_id=prefix, sha256=_payload_sha256(payload), media_type=media,
    )


def _prior(invocation: Any, argument: Any, prefix: Any) -> Any:
    refs = _input_refs(invocation)
    supplied = OutputRef.model_validate(invocation.arguments[argument])
    if not refs or supplied != refs[0] or not supplied.ref_id.startswith(prefix):
        raise ValueError("workflow_molecular_handoff_mismatch")
    return supplied


def _identity(value: Any) -> Any:
    if not isinstance(value, Mapping) or not value:
        raise ValueError("workflow_molecular_input_identity_missing")
    result = {}
    for name, item in value.items():
        if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name)
            or not isinstance(item, Mapping) or not re.fullmatch(r"[a-f0-9]{64}", str(item.get("sha256") or ""))):
            raise ValueError("workflow_molecular_input_identity_invalid")
        result[name] = {"sha256": item["sha256"]}
    return result


def _receipt(invocation: Any, state: Any="completed", blockers: Any=(), **facts: Any) -> Any:
    return StageReceipt(
        **_base_receipt_values(invocation, state=state, blockers=blockers, backend="remote"),
        qualification_ceiling="engineering_validation", **facts,
    )


def _advance(invocation: Any, invoke_tool: Any) -> Any:
    called = False

    def observed(tool: Any, arguments: Any) -> Any:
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


def _advance_checked(invocation: Any, invoke_tool: Any) -> Any:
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
            analysis_summary = _md_analysis_summary(request, result, source)
            _verify_identity_file(request["analysis_dir"], analysis_summary["analysis_output"])
            output = _ref(invocation, "parsed-molecular-output:md", {
                "input_refs": [r.model_dump(mode="json") for r in refs],
                "result_summary": analysis_summary,
            })
            return _receipt(invocation, output_refs=(output,), result_summary=analysis_summary,
                            output_collected=True, output_parsed=True, integrity_passed=True,
                            execution_requested=True,
                            execution_performed=bool(result.get("execution_performed")))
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
    parsed_ref = _prior(invocation, "parsed_output", "parsed-molecular-output:" + engine)
    collected_refs = tuple(ref for ref in _input_refs(invocation) if ref.stage_id == "collect")
    _verify_files(request["local_dir"], collected_refs)
    if engine == "md":
        summary = _validate_md_analysis_summary(invocation.arguments.get("analysis_summary"), request)
        _verify_identity_file(request["analysis_dir"], summary["analysis_output"])
        source_ref = next(
            (ref for ref in collected_refs if ref.ref_id == "artifact:" + request["analysis_source_path"]),
            None,
        )
        if source_ref is None or summary["analysis_source"]["sha256"] != source_ref.sha256:
            raise ValueError("workflow_gromacs_analysis_source_identity_mismatch")
        expected_sha = _payload_sha256({
            "input_refs": [ref.model_dump(mode="json") for ref in collected_refs],
            "result_summary": summary,
        })
        if parsed_ref.sha256 != expected_sha:
            raise ValueError("workflow_gromacs_parsed_summary_identity_mismatch")
        observation = _md_qualification_observation(summary)
        output = _ref(invocation, "molecular-qualification-observation:md", {
            "parsed_output": parsed_ref.model_dump(mode="json"),
            "collected_refs": [ref.model_dump(mode="json") for ref in collected_refs],
            "observation": observation,
        })
        return _receipt(
            invocation,
            "blocked",
            ("md_sampling_qualification_not_evaluated",),
            output_refs=(output,),
            result_summary=observation,
            output_collected=True,
            output_parsed=True,
            integrity_passed=True,
            scientific_qualification_passed=False,
        )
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


def _md_analysis_summary(request: Any, result: Any, source_ref: Any) -> Any:
    identity = _identity(result.get("output_identity"))
    name = request["analysis_output_name"]
    if result.get("output_origin") != "collected" or set(identity) != {name}:
        raise ValueError("workflow_gromacs_analysis_output_identity_incomplete")
    analysis = result.get("analysis_result")
    if not isinstance(analysis, Mapping):
        raise ValueError("workflow_gromacs_analysis_summary_missing")
    diagnostic = analysis.get("sampling_diagnostics")
    if not isinstance(diagnostic, Mapping):
        raise ValueError("workflow_gromacs_sampling_diagnostics_missing")
    output_sha = identity[name]["sha256"]
    if diagnostic.get("source_sha256") != output_sha:
        raise ValueError("workflow_gromacs_sampling_diagnostics_identity_mismatch")
    if diagnostic.get("qualification") != "not_evaluated":
        raise ValueError("workflow_gromacs_sampling_qualification_state_invalid")
    if diagnostic.get("profile_id") != "gromacs.energy.sampling-diagnostics.v1":
        raise ValueError("workflow_gromacs_sampling_diagnostics_profile_invalid")
    plot_data = analysis.get("plot_data")
    row_count = plot_data.get("row_count") if isinstance(plot_data, Mapping) else diagnostic.get("sample_count")
    sample_count = diagnostic.get("sample_count")
    if type(row_count) is not int or row_count < 1:
        raise ValueError("workflow_gromacs_analysis_row_count_missing")
    if type(sample_count) is not int or sample_count != row_count:
        raise ValueError("workflow_gromacs_analysis_sample_count_mismatch")
    return {
        "schema_version": "chem.compute.md.lifecycle-analysis-summary.v1",
        "analysis_kind": "energy",
        "analysis_output": {"name": name, "sha256": output_sha},
        "analysis_source": {"name": request["analysis_source_path"], "sha256": source_ref.sha256},
        "row_count": row_count,
        "sampling_diagnostics": dict(diagnostic),
    }


def _validate_md_analysis_summary(value: Any, request: Any) -> Any:
    if not isinstance(value, Mapping) or value.get("schema_version") != "chem.compute.md.lifecycle-analysis-summary.v1":
        raise ValueError("workflow_gromacs_analysis_summary_missing")
    output = value.get("analysis_output")
    source = value.get("analysis_source")
    diagnostic = value.get("sampling_diagnostics")
    if (
        not isinstance(output, Mapping)
        or output.get("name") != request["analysis_output_name"]
        or not isinstance(source, Mapping)
        or source.get("name") != request["analysis_source_path"]
        or not isinstance(diagnostic, Mapping)
        or diagnostic.get("source_sha256") != output.get("sha256")
        or diagnostic.get("qualification") != "not_evaluated"
        or type(value.get("row_count")) is not int
        or value["row_count"] < 1
        or type(diagnostic.get("sample_count")) is not int
        or diagnostic.get("sample_count") != value.get("row_count")
    ):
        raise ValueError("workflow_gromacs_analysis_summary_invalid")
    identity = _identity({output["name"]: {"sha256": output.get("sha256")}})
    _identity({source["name"]: {"sha256": source.get("sha256")}})
    if diagnostic.get("profile_id") != "gromacs.energy.sampling-diagnostics.v1":
        raise ValueError("workflow_gromacs_sampling_diagnostics_profile_invalid")
    return {
        "schema_version": value["schema_version"],
        "analysis_kind": "energy",
        "analysis_output": {"name": output["name"], "sha256": identity[output["name"]]["sha256"]},
        "analysis_source": {"name": source["name"], "sha256": source["sha256"]},
        "row_count": value["row_count"],
        "sampling_diagnostics": dict(diagnostic),
    }


def _verify_identity_file(directory: Any, identity: Any) -> Any:
    name, expected = identity["name"], identity["sha256"]
    if PurePosixPath(name).name != name:
        raise ValueError("workflow_molecular_artifact_name_invalid")
    path = Path(directory) / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("workflow_gromacs_analysis_output_missing")
    with path.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != expected:
            raise ValueError("workflow_gromacs_analysis_output_hash_mismatch")


def _md_qualification_observation(summary: Any) -> Any:
    diagnostic = summary["sampling_diagnostics"]
    reason = str(diagnostic.get("reason") or diagnostic.get("status") or "not_evaluated")
    limitations = list(diagnostic.get("limitations") or [])
    next_steps = [
        "核对能量分量、单位和分析窗口是否对应研究问题。",
        "明确平衡段处理依据, 并在平稳区间重新检查时间相关性和误差。",
        "用独立重复轨迹评估轨迹间差异; 单条能量曲线不能证明采样充分。",
    ]
    if reason == "too_few_samples":
        minimum = (diagnostic.get("parameters") or {}).get("minimum_samples", 32)
        next_steps.insert(
            0,
            f"当前采样点少于现有诊断尝试估计所需的 {minimum} 点, 延长轨迹或收集独立重复后重新分析。",
        )
    return {
        "schema_version": "chem.compute.md.lifecycle-qualification-observation.v1",
        "status": "not_evaluated",
        "reason": reason,
        "analysis_output": summary["analysis_output"],
        "analysis_source": summary["analysis_source"],
        "row_count": summary["row_count"],
        "sampling_diagnostics": dict(diagnostic),
        "limitations": limitations,
        "next_steps": next_steps,
        "scientific_qualification_passed": False,
        "claim_release_allowed": False,
        "publication_ready": False,
    }


def _verify_files(directory: Any, refs: Any) -> Any:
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


def _collected_refs(invocation: Any, request: Any, result: Any) -> Any:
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
