"""One comparison group: models, bounded relaxation, reevaluation and VASP lifecycle."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

from chem_compute_core.workflow_envelope import OutputRef, StageReceipt
from chem_compute_vasp.modeling import (
    AdsorbateModelingRequest,
    CandidateManifestEntry,
    CandidateStructureManifest,
    LocalMLIPScreeningSpec,
)

from chem_compute_campaign.workflow_recipe_registry import (
    RecipeParameterSource,
    WorkflowRecipe,
    WorkflowRecipeStage,
    WorkflowStepAdapter,
    _analyze_vasp_outputs,
    _base_receipt_values,
    _candidate_source_payload,
    _checked_vasp_candidate_preview,
    _collect_vasp_outputs,
    _input_refs,
    _monitor_vasp_candidate,
    _prepare_vasp_candidate,
    _qualify_vasp_candidate,
    _submit_vasp_candidate,
    _validate_vasp_candidate_handoff,
)

RECIPE_ID = "vasp.adsorption-screening-lifecycle.v1"
BACKEND = "project.adsorption-screening-lifecycle.v1"
INPUTS = ("group", "models", "relaxation", "selection", "execution")


def _configuration(inputs: Any) -> Any:
    if set(inputs) != set(INPUTS):
        raise ValueError("workflow_recipe_inputs_invalid")
    group, models = inputs["group"], inputs["models"]
    if not isinstance(group, dict) or not isinstance(group.get("comparison_group"), str) or not group["comparison_group"].strip():
        raise ValueError("adsorption_comparison_group_required")
    if (group.get("manifest") is None) == (group.get("adsorbate_request") is None):
        raise ValueError("adsorption_group_requires_one_manifest_or_adsorbate_request")
    if group.get("manifest") is not None:
        manifest = CandidateStructureManifest.model_validate(group["manifest"])
        if len(manifest.candidates) < 2:
            raise ValueError("adsorption_consensus_requires_two_candidates")
        if len({tuple(sorted(entry.structure.species)) for entry in manifest.candidates}) != 1:
            raise ValueError("adsorption_comparison_group_composition_mismatch")
    else:
        AdsorbateModelingRequest.model_validate(group["adsorbate_request"])
    if not isinstance(models, list) or not 2 <= len(models) <= 8:
        raise ValueError("adsorption_requires_two_to_eight_explicit_models")
    model_ids = [model.get("id") for model in models if isinstance(model, dict)]
    if len(model_ids) != len(models) or any(not isinstance(key, str) or not key.strip() for key in model_ids) or len(set(model_ids)) != len(models):
        raise ValueError("adsorption_model_ids_invalid")
    for model in models:
        spec = LocalMLIPScreeningSpec.model_validate(model["local_mlip"])
        if spec.optimizer_id != "none":
            raise ValueError("adsorption_initial_scoring_requires_optimizer_none")
    if set(inputs["relaxation"]) != {"optimizer_id", "fmax_ev_per_angstrom", "max_steps"}:
        raise ValueError("adsorption_relaxation_cannot_override_model_identity")
    for name in ("initial_top_k", "final_top_k"):
        value = inputs["selection"].get(name)
        if type(value) is not int or not 1 <= value <= 128:
            raise ValueError("adsorption_selection_top_k_invalid")
    if inputs["selection"]["final_top_k"] != 1:
        raise ValueError("adsorption_v1_requires_one_final_candidate_per_group")
    for model in models:
        LocalMLIPScreeningSpec.model_validate({**model["local_mlip"], **inputs["relaxation"]})
    if inputs["relaxation"].get("optimizer_id") not in {"FIRE", "BFGS"}:
        raise ValueError("adsorption_short_relaxation_optimizer_required")
    if not isinstance(inputs["execution"], dict) or inputs["execution"].get("submit_authorized") is not True:
        raise ValueError("adsorption_explicit_lifecycle_execution_required")
    if group.get("manifest") is not None and inputs["selection"]["initial_top_k"] > len(manifest.candidates):
        raise ValueError("adsorption_initial_top_k_exceeds_candidates")
    return len(models)


def _frozen_bundle(invocation: Any, selection: Any) -> Any:
    execution = invocation.arguments["execution"]
    template = execution.get("frozen_input_template")
    if template is None:
        return None
    if not isinstance(template, dict) or not template.get("version") or set(template) != {"version", "INCAR", "KPOINTS"}:
        raise ValueError("adsorption_frozen_template_version_and_two_files_required")
    root = Path(invocation.project_root).resolve()
    bundle = Path(execution["local_bundle_dir"])
    if not bundle.is_absolute() or not bundle.resolve().is_relative_to(root) or bundle.is_symlink():
        raise ValueError("adsorption_frozen_bundle_must_be_project_local")
    preview, candidate = _checked_vasp_candidate_preview(selection, saved_checkpoint=True)
    source = _candidate_source_payload(preview, candidate)
    poscar = candidate.poscar_preview.replace("\r\n", "\n").replace("\r", "\n")
    if not poscar.endswith("\n"):
        poscar += "\n"
    contents = {"POSCAR": poscar.encode()}
    for name in ("INCAR", "KPOINTS"):
        entry = template[name]
        path = Path(entry["path"])
        if not path.is_absolute() or path.is_symlink() or any(parent.is_symlink() for parent in path.parents):
            raise ValueError("adsorption_frozen_template_path_invalid:" + name)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError("adsorption_frozen_template_hash_changed:" + name)
        contents[name] = data
    for name, data in contents.items():
        path = bundle / name
        if path.is_symlink() or (path.exists() and (not path.is_file() or path.read_bytes() != data)):
            raise ValueError("adsorption_frozen_bundle_conflict:" + name)
    bundle.mkdir(parents=True, exist_ok=True)
    if any(parent.is_symlink() for parent in bundle.parents):
        raise ValueError("adsorption_frozen_bundle_symlink")
    for name, data in contents.items():
        path = bundle / name
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(data)
    return {"local_bundle_dir": str(bundle), "candidate_source": source,
            "template_identity": template,
            "expected_input_identity": {name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)} for name, data in contents.items()}}


def expand_adsorption_recipe(inputs: Any=None) -> Any:
    count = _configuration(inputs) if inputs is not None else 2
    sources = {name: RecipeParameterSource(source="recipe_input", input_name=name) for name in INPUTS}
    stages = []

    def stage(key: Any, *, kind: Any="operation", tool: Any="chem_compute_project_structure_screen", effect: Any="local_write", parents: Any=(), refs: Any=None) -> Any:
        bindings = {name: RecipeParameterSource(source="output_ref", predecessor_stage=parent, output_index=0)
                    for name, parent in (refs or {}).items()}
        stages.append(WorkflowRecipeStage(stage_id=key, tool_name=tool, backend=BACKEND,
                                         stage_kind=kind, side_effect_level=effect,
                                         depends_on=tuple(parents), argument_sources={**sources, **bindings}))

    initial = [f"initial-{index:02}" for index in range(count)]
    for index, key in enumerate(initial):
        stage(key, effect="process_execution", parents=tuple(dict.fromkeys((initial[0], initial[index-1]))) if index else (),
              refs={"initial_manifest": initial[0]} if index else {})
    stage("initial-consensus", tool="chem_compute_call_tool", parents=initial,
          refs={key: key for key in initial})
    relaxed = [f"relax-{index:02}" for index in range(count)]
    for index, key in enumerate(relaxed):
        stage(key, effect="process_execution", parents=("initial-consensus", relaxed[index-1]) if index else ("initial-consensus",),
              refs={"selected": "initial-consensus"})
    stage("relaxed-manifest", parents=relaxed, refs={key: key for key in relaxed})
    rescored = [f"rescore-{index:02}" for index in range(count)]
    for index, key in enumerate(rescored):
        stage(key, effect="process_execution", parents=("relaxed-manifest", rescored[index-1]) if index else ("relaxed-manifest",),
              refs={"relaxed": "relaxed-manifest"})
    stage("select", tool="chem_compute_call_tool", parents=rescored, refs={key: key for key in rescored})
    stage("validate-selection", effect="none", parents=("select",), refs={"selection_output": "select"})
    stage("prepare", kind="prepare", tool="chem_compute_project_prepare", effect="remote_write",
          parents=("select", "validate-selection"), refs={"selection_output": "select", "candidate_handoff": "validate-selection"})
    stage("submit", kind="submit", tool="chem_compute_project_submit", effect="remote_write",
          parents=("prepare",), refs={"prepared_input": "prepare"})
    stages[-1] = stages[-1].model_copy(update={"argument_sources": {
        **stages[-1].argument_sources, "expected_input_identity": RecipeParameterSource(
            source="receipt_field", predecessor_stage="prepare", receipt_field="input_identity"),
    }})
    for key, kind, tool, parent, field, effect in (
        ("monitor", "monitor", "chem_compute_project_status", "submit", "scheduler_job", "read_only"),
        ("collect", "collect", "chem_compute_project_collect", "monitor", "scheduler_observation", "local_write"),
        ("parse", "analyze", "chem_compute_project_analyze", "collect", "collected_output", "read_only"),
        ("qualify", "qualify", "chem_compute_real_run_qualify", "parse", "parsed_output", "read_only"),
    ):
        stage(key, kind=kind, tool=tool, effect=effect, parents=(parent,), refs={field: parent})
    return WorkflowRecipe(recipe_id=RECIPE_ID, input_names=INPUTS, stages=tuple(stages))


def registered_adsorption_workflow() -> Any:
    recipe = expand_adsorption_recipe()
    return recipe, tuple(WorkflowStepAdapter(tool, BACKEND, _dispatch) for tool in sorted({stage.tool_name for stage in recipe.stages}))


def _path(invocation: Any, stage: Any) -> Any:
    root = os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
    if not root or not Path(root).is_absolute():
        raise ValueError("adsorption_checkpoint_evidence_root_required")
    project = hashlib.sha256(str(Path(invocation.project_root).resolve()).encode()).hexdigest()[:24]
    return Path(root) / "adsorption-workflows" / project / invocation.workflow_id / (stage + ".json")


def _save(invocation: Any, payload: Any) -> Any:
    data = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    path = _path(invocation, invocation.stage.stage_id)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != data:
            raise ValueError("adsorption_checkpoint_conflict")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
    digest = hashlib.sha256(data).hexdigest()
    return OutputRef(workflow_id=invocation.workflow_id, recipe_id=invocation.recipe_id,
                     stage_id=invocation.stage.stage_id, attempt_id=invocation.attempt_id,
                     ref_id="adsorption-checkpoint:" + digest, sha256=digest, media_type="application/json")


def _load(invocation: Any, ref: Any) -> Any:
    if isinstance(ref, dict):
        ref = OutputRef.model_validate(ref)
    if ref not in _input_refs(invocation) or ref.workflow_id != invocation.workflow_id:
        raise ValueError("adsorption_checkpoint_handoff_mismatch")
    path = _path(invocation, ref.stage_id)
    data = path.read_bytes()
    if path.is_symlink() or hashlib.sha256(data).hexdigest() != ref.sha256:
        raise ValueError("adsorption_checkpoint_hash_mismatch")
    return json.loads(data)


def _completed(invocation: Any, payload: Any) -> Any:
    ref = _save(invocation, payload)
    process = invocation.stage.side_effect_level == "process_execution"
    return StageReceipt(**_base_receipt_values(invocation, state="completed", backend="local"),
                        output_refs=(ref,), output_collected=True, integrity_passed=True,
                        execution_requested=process, execution_performed=process,
                        process_started=process, execution_completed=process,
                        result_summary={"checkpoint_path": str(_path(invocation, invocation.stage.stage_id)),
                                        "checkpoint_sha256": ref.sha256}, qualification_ceiling="engineering_validation")


def _screen(invocation: Any, invoke: Any, model: Any, *, manifest: Any=None, source: Any=None, relax: Any=False, top_k: Any=1) -> Any:
    spec = {**model["local_mlip"], **(invocation.arguments["relaxation"] if relax else {})}
    result = invoke("chem_compute_project_structure_screen", {
        "project_root": invocation.project_root, **({"manifest": manifest} if manifest is not None else source),
        "mode": "execute_local", "backend": "local_mlip", "local_mlip": spec,
        "metric": "potential_energy", "unit": "eV", "top_k": top_k,
        "tie_break": "score_ascending_candidate_id", "failure_policy": "fail_all", "receipt_ttl_seconds": 3600,
    })
    if result.get("status") != "ok" or result.get("local_backend_executed") is not True:
        raise ValueError("adsorption_screening_failed:" + str(result.get("blockers", result.get("status"))))
    preview = result.get("vasp_prepare_preview")
    checked, _ = _checked_vasp_candidate_preview({"candidate_prepare_preview": preview,
                                                 "selected_candidate_id": preview["selected_candidates"][0]["candidate_id"]})
    receipt = checked.screening_receipt
    if receipt.backend != "local_mlip" or receipt.model_id != spec["model_id"] or receipt.weights_sha256 != spec["weights_sha256"]:
        raise ValueError("adsorption_screening_model_provenance_mismatch")
    if manifest is not None and checked.manifest_sha256 != manifest["content_sha256"]:
        raise ValueError("adsorption_screening_manifest_identity_mismatch")
    if relax and any(score.optimizer_id != spec["optimizer_id"] or score.optimized_structure is None for score in receipt.candidate_scores):
        raise ValueError("adsorption_relaxed_final_structure_missing")
    compositions = {tuple(sorted(entry.structure.species)) for entry in checked.source_manifest.candidates}
    if len(compositions) != 1:
        raise ValueError("adsorption_comparison_group_composition_mismatch")
    return {"model_id": model["id"], "model_configuration": spec,
            "input_checkpoints": [ref.model_dump(mode="json") for ref in _input_refs(invocation)],
            "model_provenance": result.get("model_provenance"), "preview": preview}


def _consensus(invocation: Any, invoke: Any, records: Any, top_k: Any) -> Any:
    rows = []
    for record in records:
        for score in record["preview"]["screening_receipt"]["candidate_scores"]:
            rows.append({"comparison_group": invocation.arguments["group"]["comparison_group"],
                         "candidate_id": score["candidate_id"], "model": record["model_id"],
                         "energy_ev": score["score"], "status": "ok",
                         "weight_ref": record["model_configuration"]["weights_sha256"]})
    result = invoke("chem_compute_call_tool", {"server": "ml", "tool": "mlip_compare_model_agreement",
                                              "arguments": {"result_rows": rows, "top_k": top_k}})
    if result.get("status") != "ok" or len(result.get("comparisons", [])) != 1:
        raise ValueError("adsorption_consensus_incomplete:" + str(result.get("issues", result.get("status"))))
    if any(row.get("model_count") != len(records) or row.get("missing_models") for row in result["comparisons"][0]["candidates"]):
        raise ValueError("adsorption_consensus_model_coverage_incomplete")
    return result


def _manifest_subset(manifest: Any, candidate_ids: Any, name: Any) -> Any:
    checked = CandidateStructureManifest.model_validate(manifest)
    source_ref = "campaign:" + name
    entries = [entry.model_copy(update={"source_ref": source_ref + "/candidate:" + entry.candidate_id})
               for entry in checked.candidates if entry.candidate_id in candidate_ids]
    if len(entries) != len(candidate_ids):
        raise ValueError("adsorption_selection_candidate_missing")
    return CandidateStructureManifest.issue(manifest_id=name, source_kind="campaign_candidate_manifest",
                                             source_ref=source_ref, candidates=entries).model_dump(mode="json")


def _dispatch(invocation: Any, invoke_tool: Any) -> Any:
    def invoke(tool: Any, arguments: Any) -> Any:
        try:
            result = invoke_tool(tool, arguments)
        except Exception as exc:
            # Preserve the runner's side-effect uncertainty instead of replaying a tool.
            cast(Any, exc).adsorption_tool_invocation = True
            raise
        if tool == "chem_compute_call_tool" and "call_status" in result:
            if result.get("call_status") != "ok":
                raise ValueError("adsorption_domain_call_failed:" + str(result.get("error")))
            return result["result"]
        return result

    try:
        return _advance(invocation, invoke)
    except (KeyError, OSError, RuntimeError, StopIteration, TypeError, ValueError) as exc:
        if getattr(exc, "adsorption_tool_invocation", False):
            raise
        return StageReceipt(**_base_receipt_values(invocation, state="blocked", blockers=(str(exc),), backend="local"))


def _advance(invocation: Any, invoke: Any) -> Any:
    original_invocation = invocation
    args = invocation.arguments
    key = invocation.stage.stage_id
    models = args["models"]
    if key.startswith("initial-") and key != "initial-consensus":
        index = int(key.rsplit("-", 1)[1])
        first = _load(invocation, args["initial_manifest"]) if index else None
        source = {name: args["group"][name] for name in ("manifest", "adsorbate_request") if args["group"].get(name) is not None}
        record = _screen(invocation, invoke, models[index], manifest=first["preview"]["source_manifest"] if first else None, source=source)
        return _completed(invocation, record)
    if key == "initial-consensus":
        records = [_load(invocation, args[f"initial-{index:02}"]) for index in range(len(models))]
        consensus = _consensus(invocation, invoke, records, args["selection"]["initial_top_k"])
        selected = consensus["comparisons"][0]["consensus_top_k_candidate_ids_including_boundary_ties"]
        manifest = _manifest_subset(records[0]["preview"]["source_manifest"], selected, "adsorption-initial-selection")
        return _completed(invocation, {"manifest": manifest, "consensus": consensus,
                                       "input_records": [ref.model_dump(mode="json") for ref in _input_refs(invocation)]})
    if key.startswith("relax-"):
        selected = _load(invocation, args["selected"])
        record = _screen(invocation, invoke, models[int(key.rsplit("-", 1)[1])], manifest=selected["manifest"],
                         relax=True, top_k=len(selected["manifest"]["candidates"]))
        return _completed(invocation, record)
    if key == "relaxed-manifest":
        entries, lineage = [], []
        for index in range(len(models)):
            ref = args[f"relax-{index:02}"]
            record = _load(invocation, ref)
            for candidate in record["preview"]["selected_candidates"]:
                suffix = hashlib.sha256(candidate["candidate_id"].encode()).hexdigest()[:12]
                candidate_id = candidate["candidate_id"][:95] + f"-{suffix}-relax-{index:02}"
                entries.append(CandidateManifestEntry(candidate_id=candidate_id,
                    source_ref="campaign:adsorption-relaxed/candidate:" + candidate_id,
                    geometry_group=args["group"]["comparison_group"], structure_sha256=candidate["structure_sha256"],
                    structure=candidate["structure"]))
                lineage.append({"candidate_id": candidate_id, "source_candidate_id": candidate["candidate_id"],
                                "relaxation_model": record["model_id"], "relaxation_record": ref,
                                "optimized_structure_sha256": candidate["structure_sha256"]})
        if len(entries) > 128:
            raise ValueError("adsorption_relaxed_manifest_exceeds_128_candidates")
        manifest = CandidateStructureManifest.issue(manifest_id="adsorption-relaxed-candidates",
            source_kind="campaign_candidate_manifest", source_ref="campaign:adsorption-relaxed", candidates=entries)
        return _completed(invocation, {"manifest": manifest.model_dump(mode="json"), "lineage": lineage})
    if key.startswith("rescore-"):
        relaxed = _load(invocation, args["relaxed"])
        record = _screen(invocation, invoke, models[int(key.rsplit("-", 1)[1])], manifest=relaxed["manifest"],
                         top_k=len(relaxed["manifest"]["candidates"]))
        record["relaxation_lineage"] = relaxed["lineage"]
        return _completed(invocation, record)
    if key == "select":
        records = [_load(invocation, args[f"rescore-{index:02}"]) for index in range(len(models))]
        consensus = _consensus(invocation, invoke, records, 1)
        candidates = consensus["comparisons"][0]["candidates"]
        selected = min(candidates, key=lambda row: (row["consensus_mean_normalized_rank"], row["candidate_id"]))["candidate_id"]
        preview = records[0]["preview"]
        checked, candidate = _checked_vasp_candidate_preview({"candidate_prepare_preview": preview, "selected_candidate_id": selected}, saved_checkpoint=True)
        return _completed(invocation, {"candidate_prepare_preview": checked.model_dump(mode="json"),
                                       "selected_candidate_id": candidate.candidate_id, "consensus": consensus,
                                       "reevaluation_records": [ref.model_dump(mode="json") for ref in _input_refs(invocation)],
                                       "relaxation_lineage": records[0]["relaxation_lineage"]})

    handlers = {"validate-selection": _validate_vasp_candidate_handoff, "prepare": _prepare_vasp_candidate,
                "submit": _submit_vasp_candidate, "monitor": _monitor_vasp_candidate,
                "collect": _collect_vasp_outputs, "parse": _analyze_vasp_outputs, "qualify": _qualify_vasp_candidate}
    merged = {**args["execution"], **{name: value for name, value in args.items() if name not in INPUTS}}
    if key in {"validate-selection", "prepare"}:
        selection = _load(invocation, args["selection_output"])
        merged.update(candidate_prepare_preview=selection["candidate_prepare_preview"], selected_candidate_id=selection["selected_candidate_id"])
        refs = tuple(ref for ref in _input_refs(invocation) if ref.stage_id != "select")
        handoffs = tuple(handoff.model_copy(update={"input_refs": tuple(ref for ref in handoff.input_refs if ref in refs)})
                         for handoff in invocation.handoffs if any(ref in refs for ref in handoff.input_refs))
        invocation = replace(invocation, handoffs=handoffs)
    frozen = _frozen_bundle(original_invocation, selection) if key == "prepare" else None
    if frozen:
        _save(original_invocation, {"selected": args["selection_output"], **frozen})

        def prepare_frozen(tool: Any, values: Any) -> Any:
            values = {name: value for name, value in values.items() if name != "input_bundle_arguments"}
            values.update(local_bundle_dir=frozen["local_bundle_dir"],
                          expected_input_identity=frozen["expected_input_identity"])
            result = invoke(tool, values)
            identity = (result.get("prepare_stages") or {}).get("input_identity") or result.get("input_identity") or {}
            if any(identity.get(name, {}).get("sha256") != details["sha256"] for name, details in frozen["expected_input_identity"].items()):
                return {**result, "status": "blocked", "blockers": ["adsorption_frozen_input_readback_mismatch"]}
            return result

        receipt = handlers[key](replace(invocation, arguments=merged), prepare_frozen)
    else:
        receipt = handlers[key](replace(invocation, arguments=merged), invoke)
    base = _base_receipt_values(original_invocation, state=receipt.state, backend=receipt.backend)
    return receipt.model_copy(update={field: base[field] for field in ("input_refs", "input_hash", "predecessor_refs")})
