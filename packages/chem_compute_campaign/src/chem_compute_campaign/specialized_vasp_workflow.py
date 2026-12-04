"""Connect three finite VASP series to the existing durable recipe runner."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

from chem_compute_core.workflow_envelope import OutputRef, StageReceipt
from chem_compute_vasp.modeling.specialized import (
    build_specialized_series,
    read_specialized_observation,
    specialized_analysis_calls,
)

from chem_compute_campaign.workflow_recipe_registry import (
    RecipeParameterSource,
    WorkflowRecipe,
    WorkflowRecipeStage,
    WorkflowStepAdapter,
    _analyze_vasp_outputs,
    _base_receipt_values,
    _collect_vasp_outputs,
    _input_refs,
    _monitor_vasp_candidate,
    _payload_sha256,
    _project_lifecycle_arguments,
    _safe_vasp_prepared_identity,
    _submit_vasp_candidate,
)

SPECIALIZED_RECIPE_IDS = tuple(f"vasp.{kind}-lifecycle.v1" for kind in ("phonon", "elastic", "defect"))
_BACKEND = "project.specialized-vasp-series.v1"
_INPUTS = ("modeling_request", "analysis_parameters", "execution")
_FILES = ["POSCAR", "INCAR", "KPOINTS", "OUTCAR", "vasprun.xml", "CONTCAR"]


def _kind(recipe_id: Any) -> Any:
    return recipe_id.split(".")[1].removesuffix("-lifecycle")


def registered_specialized_workflows() -> Any:
    recipes = tuple(expand_specialized_recipe(recipe_id, None) for recipe_id in SPECIALIZED_RECIPE_IDS)
    tools = {stage.tool_name for recipe in recipes for stage in recipe.stages}
    return recipes, tuple(WorkflowStepAdapter(tool, _BACKEND, _dispatch) for tool in sorted(tools))


def expand_specialized_recipe(recipe_id: Any, inputs: Any) -> Any:
    """Only this registered template may expand; callers cannot supply a DAG."""
    series = _series(recipe_id, inputs) if inputs is not None else [{"key": "candidate-000"}]
    sources = {name: RecipeParameterSource(source="recipe_input", input_name=name) for name in _INPUTS}
    stages = []

    def stage(key: Any, tool: Any, kind: Any, effect: Any, parents: Any=(), bindings: Any=None) -> Any:
        stages.append(WorkflowRecipeStage(
            stage_id=key, tool_name=tool, backend=_BACKEND, stage_kind=kind,
            side_effect_level=effect, depends_on=parents,
            argument_sources={**sources, **(bindings or {})},
        ))

    def ref(parent: Any, name: Any) -> Any:
        return {name: RecipeParameterSource(source="output_ref", predecessor_stage=parent, output_index=0)}

    stage("generate", "chem_compute_call_tool", "operation", "none")
    previous = "generate"
    parsed = []
    for entry in series:
        key = entry["key"]
        prepare, submit, monitor, collect, parse = (f"{key}-{s}" for s in (
            "prepare", "submit", "monitor", "collect", "parse"))
        parents = tuple(dict.fromkeys(("generate", previous)))
        stage(prepare, "chem_compute_project_prepare", "prepare", "remote_write", parents,
              ref("generate", "generated_series"))
        identity = {"expected_input_identity": RecipeParameterSource(
            source="receipt_field", predecessor_stage=prepare, receipt_field="input_identity")}
        stage(submit, "chem_compute_project_submit", "submit", "remote_write", (prepare,),
              {**ref(prepare, "prepared_input"), **identity})
        stage(monitor, "chem_compute_project_status", "monitor", "read_only", (submit,),
              ref(submit, "scheduler_job"))
        stage(collect, "chem_compute_project_collect", "collect", "local_write", (monitor, prepare),
              {**ref(monitor, "scheduler_observation"), **identity})
        stage(parse, "chem_compute_project_analyze", "analyze", "local_write", (collect,),
              ref(collect, "collected_output"))
        parsed.append(parse)
        previous = parse
    stage("analyze", "chem_compute_call_tool", "analyze", "local_write", tuple(parsed))
    stage("qualification", "chem_compute_project_workflow", "qualify", "local_write", ("analyze",),
          ref("analyze", "analysis_output"))
    return WorkflowRecipe(recipe_id=recipe_id, input_names=_INPUTS, stages=tuple(stages))


def _series(recipe_id: Any, inputs: Any) -> Any:
    if set(inputs) != set(_INPUTS):
        raise ValueError("workflow_recipe_inputs_invalid")
    return build_specialized_series(_kind(recipe_id), inputs["modeling_request"], inputs["analysis_parameters"])


def _ref(invocation: Any, prefix: Any, digest: Any) -> Any:
    return OutputRef(workflow_id=invocation.workflow_id, recipe_id=invocation.recipe_id,
                     stage_id=invocation.stage.stage_id, attempt_id=invocation.attempt_id,
                     ref_id=prefix + digest, sha256=digest, media_type="application/json")


def _completed(invocation: Any, refs: Any, **values: Any) -> Any:
    backend = values.pop("backend", "local")
    return StageReceipt(**_base_receipt_values(invocation, state="completed", backend=backend),
                        output_refs=tuple(refs), qualification_ceiling="engineering_validation", **values)


def _path(invocation: Any, name: Any) -> Any:
    root = Path(invocation.project_root or "")
    if not root.is_absolute():
        raise ValueError("specialized_project_root_must_be_absolute")
    return root / ".chem-compute" / "specialized" / invocation.workflow_id / (name + ".json")


def _save(invocation: Any, payload: Any) -> Any:
    path = _path(invocation, invocation.stage.stage_id)
    content = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    if path.exists():
        if path.is_symlink() or path.read_bytes() != content:
            raise ValueError("specialized_receipt_file_conflict")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(content)
    return _ref(invocation, "specialized-record:", hashlib.sha256(content).hexdigest())


def _load(invocation: Any, ref: Any) -> Any:
    path = _path(invocation, ref.stage_id)
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != ref.sha256:
        raise ValueError("specialized_record_hash_mismatch")
    return json.loads(path.read_text())


def _entry_context(invocation: Any, series: Any) -> Any:
    key = invocation.stage.stage_id.rsplit("-", 1)[0]
    entry = next(item for item in series if item["key"] == key)
    execution = dict(invocation.arguments["execution"])
    if execution.get("backend") != "remote" or execution.get("submit_authorized") is not True:
        raise ValueError("specialized_remote_execution_and_submit_authorized_required")
    if not execution.get("resources"):
        raise ValueError("specialized_explicit_resources_required")
    incar = execution.get("incar_overrides", {})
    if any(incar.get(name) != value for name, value in {"NSW": 0, "IBRION": -1, "ISIF": 2}.items()):
        raise ValueError("specialized_v1_requires_explicit_NSW0_IBRIONminus1_ISIF2")
    if "NELECT" in incar:
        raise ValueError("specialized_v1_neutral_electron_count_cannot_be_overridden")
    for name in ("workdir", "local_bundle_dir", "local_dir", "remote_workdir"):
        value = execution.get(name)
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError("specialized_absolute_execution_paths_required")
        execution[name] = str(Path(value) / key)
    execution["task_id"] = execution["task_id"] + "." + key
    # These are static force/stress/energy calculations; the specialized
    # interpretation belongs to the final series analyzer, not a DFPT profile.
    execution.update(task_family="static", artifact_names=_FILES, analysis_kind="output")
    return entry, replace(invocation, arguments={**invocation.arguments, **execution})


def _runtime_arguments(context: Any) -> Any:
    return {name: context.arguments[name] for name in (
        "module", "executable", "launcher", "mpi_type", "mpi_library")
        if context.arguments.get(name) is not None}


def _dispatch(invocation: Any, invoke_tool: Any) -> Any:
    try:
        return _advance(invocation, invoke_tool)
    except (KeyError, OSError, RuntimeError, StopIteration, TypeError, ValueError) as exc:
        # Do not catch exceptions from a side-effecting public tool: the
        # existing runner must preserve its unknown, non-replayable outcome.
        if getattr(exc, "specialized_tool_invocation", False):
            raise
        reason = " ".join(str(exc).split())[:4000] or type(exc).__name__
        return StageReceipt(**_base_receipt_values(invocation, state="blocked", blockers=(reason,), backend="local"))


def _advance(invocation: Any, invoke_tool: Any) -> Any:
    def invoke(tool: Any, arguments: Any) -> Any:
        try:
            result = invoke_tool(tool, arguments)
            if tool == "chem_compute_call_tool" and "call_status" in result:
                if result.get("call_status") != "ok":
                    raise ValueError("specialized_domain_tool_failed:" + str(result.get("error")))
                return result.get("result") or result.get("payload") or {}
            return result
        except Exception as exc:
            cast(Any, exc).specialized_tool_invocation = True
            raise

    series = _series(invocation.recipe_id, {name: invocation.arguments[name] for name in _INPUTS})
    kind = _kind(invocation.recipe_id)
    stage = invocation.stage.stage_id
    if stage == "generate":
        tool = {"phonon": "vasp_modeling_phonon_displacements", "elastic": "vasp_modeling_elastic_strains",
                "defect": "vasp_modeling_defect_candidates"}[kind]
        result = invoke("chem_compute_call_tool", {"server": "vasp", "tool": tool,
                        "arguments": invocation.arguments["modeling_request"]})
        expected = [item["metadata"]["candidate"] for item in series if item["metadata"]["role"] == "candidate"]
        if result.get("status") != "ok" or result.get("candidates") != expected:
            raise ValueError("specialized_public_generator_candidate_identity_mismatch")
        # Validate the execution contract before writing the first input.
        _entry_context(replace(invocation, stage=invocation.stage.model_copy(
            update={"stage_id": series[0]["key"] + "-prepare"})), series)
        return _completed(invocation, [_ref(invocation, "specialized-series:", _payload_sha256(series))],
                          output_collected=True, integrity_passed=True)
    if stage == "analyze":
        refs = _input_refs(invocation)
        if [ref.stage_id for ref in refs] != [item["key"] + "-parse" for item in series]:
            raise ValueError("specialized_result_series_order_or_identity_mismatch")
        observations = [_load(invocation, ref) for ref in refs]
        for item, entry in zip(observations, series, strict=True):
            if item["key"] != entry["key"] or item["structure_sha256"] != entry["structure"]["content_sha256"]:
                raise ValueError("specialized_result_structure_identity_mismatch")
            _, context = _entry_context(replace(invocation, stage=invocation.stage.model_copy(
                update={"stage_id": entry["key"] + "-parse"})), series)
            for name, digest in item["artifact_hashes"].items():
                if hashlib.sha256((Path(context.arguments["local_dir"]) / name).read_bytes()).hexdigest() != digest:
                    raise ValueError("specialized_collected_output_changed_after_parse")
            if (item["force_unit"], item["stress_unit"], item["energy_unit"], item["energy_kind"]) != (
                "eV/angstrom", "GPa", "eV", "e_0_energy"):
                raise ValueError("specialized_result_units_mismatch")
        results = []
        for tool, arguments in specialized_analysis_calls(kind, invocation.arguments["modeling_request"],
                                                         invocation.arguments["analysis_parameters"], observations):
            result = invoke("chem_compute_call_tool", {"server": "vasp", "tool": tool, "arguments": arguments})
            if result.get("status") != "ok" or not result.get("input_sha256"):
                raise ValueError("specialized_analysis_not_completed")
            results.append(result)
        ref = _save(invocation, {"kind": kind, "results": results, "observations": observations,
                                "scientific_qualification_passed": False, "claim_release": False})
        return _completed(invocation, [ref], files_written=True, output_collected=True,
                          output_parsed=True, integrity_passed=True)
    if stage == "qualification":
        refs = _input_refs(invocation)
        if len(refs) != 1 or refs[0].stage_id != "analyze" or OutputRef.model_validate(
                invocation.arguments["analysis_output"]) != refs[0]:
            raise ValueError("specialized_analysis_handoff_mismatch")
        analysis = _load(invocation, refs[0])
        ref = _save(invocation, {"analysis_ref": refs[0].model_dump(mode="json"),
                    "analysis_kind": analysis["kind"], "scientific_qualification_passed": False,
                    "qualification_status": "not_established", "claim_release": False,
                    "publication_ready": False, "limitations": [
                        "static_engineering_series_only; no convergence study or independent scientific review",
                        "elastic_v1_is_clamped_ion_infinitesimal_strain_with_host_stress_subtraction",
                        "defect_v1_is_unrelaxed_neutral_with_explicit_chemical_potentials_and_calculated_references"]})
        return _completed(invocation, [ref], files_written=True, output_collected=True, integrity_passed=True)
    entry, context = _entry_context(invocation, series)
    operation = stage.rsplit("-", 1)[1]
    if operation == "prepare":
        generated = [ref for ref in _input_refs(invocation) if ref.stage_id == "generate"]
        if len(generated) != 1 or generated[0].sha256 != _payload_sha256(series) or OutputRef.model_validate(
                invocation.arguments["generated_series"]) != generated[0]:
            raise ValueError("specialized_generated_series_handoff_mismatch")
        args = context.arguments
        result = invoke("chem_compute_project_prepare", {
            **_project_lifecycle_arguments(args, project_root=context.project_root),
            **_runtime_arguments(context),
            "engine": "vasp", "execute": True, "local_bundle_dir": args["local_bundle_dir"],
            "input_bundle_arguments": {**{name: args[name] for name in (
                "potential_family", "potential_mapping", "kpoints_strategy", "kpoints", "incar_overrides")
                if args.get(name) is not None}, "poscar_content": entry["poscar"]},
        })
        prepared = result.get("prepare_stages") or {}
        identity = _safe_vasp_prepared_identity(prepared.get("input_identity") or {})
        if (prepared.get("readback_verified") is not True
            or not {"POSCAR", "INCAR", "KPOINTS", "POTCAR"}.issubset(identity)
            or identity.get("POSCAR", {}).get("sha256") != hashlib.sha256(entry["poscar"].encode()).hexdigest()
            or result.get("blockers") or result.get("execution_performed") is not True):
            blockers = ["specialized_prepared_input_readback_unverified", *(result.get("blockers") or [])]
            error = result.get("error")
            if isinstance(error, dict) and error.get("code"):
                blockers.append(str(error["code"]))
            staging = prepared.get("remote_staging") or {}
            execution = staging.get("execution") or {}
            diagnostic = _save(invocation, {
                "status": result.get("status"), "blockers": blockers,
                "remote_staging": {name: execution.get(name) for name in ("status", "exit_code", "stderr")},
            })
            return StageReceipt(**_base_receipt_values(
                invocation, state="blocked", blockers=tuple(blockers), backend="remote"),
                output_refs=(diagnostic,), input_identity=identity,
                execution_requested=True, execution_performed=result.get("execution_performed") is True,
                files_written=result.get("files_written") is True, exit_code=execution.get("exit_code"))
        return _completed(invocation, [_ref(invocation, "vasp-prepared-input:", _payload_sha256(
            {"entry": entry, "input_identity": identity}))], input_identity=identity,
            execution_requested=True, execution_performed=True, files_written=True,
            output_collected=True, integrity_passed=True, backend="remote")
    if operation == "submit":
        return _submit_vasp_candidate(context, lambda tool, args: invoke(
            tool, {**args, **_runtime_arguments(context)}))
    if operation == "monitor":
        return _monitor_vasp_candidate(context, invoke)
    if operation == "collect":
        observation = OutputRef.model_validate(context.arguments["scheduler_observation"])
        monitor_handoff = tuple(h for h in context.handoffs if any(
            ref.stage_id == observation.stage_id for ref in h.input_refs))
        if not monitor_handoff or observation not in _input_refs(replace(context, handoffs=monitor_handoff)):
            raise ValueError("specialized_scheduler_observation_mismatch")
        receipt = _collect_vasp_outputs(context, invoke)
        if receipt.state != "completed":
            return receipt
        expected = context.arguments["expected_input_identity"]
        for ref in receipt.output_refs:
            name = ref.ref_id.removeprefix("artifact:")
            if name in {"POSCAR", "INCAR", "KPOINTS"} and ref.sha256 != expected.get(name, {}).get("sha256"):
                raise ValueError("specialized_collected_input_hash_mismatch")
        return receipt
    if operation == "parse":
        receipt = _analyze_vasp_outputs(context, invoke)
        if receipt.state != "completed":
            return receipt
        refs = _input_refs(context)
        for ref in refs:
            name = ref.ref_id.removeprefix("artifact:")
            if hashlib.sha256((Path(context.arguments["local_dir"]) / name).read_bytes()).hexdigest() != ref.sha256:
                raise ValueError("specialized_parser_collected_hash_mismatch")
        parsed_observation = read_specialized_observation(context.arguments["local_dir"], entry)
        parsed_observation["artifact_hashes"] = {ref.ref_id.removeprefix("artifact:"): ref.sha256 for ref in refs}
        parsed_observation["parser_ref"] = receipt.output_refs[0].model_dump(mode="json")
        return _completed(invocation, [_save(invocation, parsed_observation)], files_written=True,
                          output_collected=True, output_parsed=True, integrity_passed=True)
    raise ValueError("specialized_operation_not_registered")
