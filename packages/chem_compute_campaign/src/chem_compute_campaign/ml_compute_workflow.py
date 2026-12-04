"""Finite wiring of the existing CSV/random-forest workers and ML/VASP tools.

The router remains the only tool boundary. Workers use the original public CLI
through local-runtime; this module introduces neither a trainer nor a scheduler.
Stage documents retain the exact domain replies and are hash-bound typed outputs.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from chem_compute_core.authorization import AuthorizationTicketModel, SideEffectLevel
from chem_compute_core.engine_worker import WorkerExecutionRequest, worker_command_descriptor
from chem_compute_core.file_output import write_new_bytes
from chem_compute_core.local_engine_files import local_reference_path, verify_artifact_file
from chem_compute_core.workflow_envelope import OutputRef, StageReceipt

from chem_compute_campaign.workflow_recipe_registry import (
    RecipeParameterSource,
    WorkflowRecipe,
    WorkflowRecipeStage,
    WorkflowStepAdapter,
    _base_receipt_values,
    _input_refs,
    _payload_sha256,
)

RECIPE_ID = "ml.random-forest-compute.v1"
_BACKEND = "local.ml-random-forest-compute.v1"
_TOOL = "chem_compute_call_tool"
_STAGES = (
    "freeze",
    "prepare-inputs",
    "training-manifest",
    "train",
    "evaluate",
    "infer",
    "import-predictions",
    "rank",
    "enqueue-candidate",
    "prepare-vasp",
    "plan-states",
    "enqueue-states",
)


def registered_ml_compute_workflow() -> Any:
    stages = []
    for index, name in enumerate(_STAGES):
        sources = {"request": RecipeParameterSource(source="recipe_input", input_name="request")}
        if index:
            sources["previous"] = RecipeParameterSource(
                source="output_ref", predecessor_stage=_STAGES[index - 1], output_index=0
            )
        stages.append(
            WorkflowRecipeStage(
                stage_id=name,
                tool_name=_TOOL,
                backend=_BACKEND,
                depends_on=(_STAGES[index - 1],) if index else (),
                side_effect_level="process_execution"
                if name in {"train", "infer"}
                else "local_write",
                argument_sources=sources,
            )
        )
    return (
        WorkflowRecipe(recipe_id=RECIPE_ID, input_names=("request",), stages=tuple(stages)),
        (WorkflowStepAdapter(_TOOL, _BACKEND, _advance),),
    )


def _bytes(value: Any) -> Any:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def _digest(raw: Any) -> Any:
    return hashlib.sha256(raw).hexdigest()


def _path(root: Any, path: Any) -> Any:
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts or not path.is_relative_to(root):
        raise ValueError("workflow_ml_path_outside_scope")
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        raise ValueError("workflow_ml_symlink_forbidden")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("workflow_ml_path_outside_scope")
    return path


def _read(path: Any, expected: Any=None) -> Any:
    if path.stat().st_size > 128_000_000:
        raise ValueError("workflow_ml_document_too_large")
    raw = path.read_bytes()
    if expected is not None and _digest(raw) != expected:
        raise ValueError("workflow_ml_predecessor_hash_mismatch")
    return json.loads(raw)


def _receipt(inv: Any, state: Any="completed", blockers: Any=(), **facts: Any) -> Any:
    return StageReceipt(
        **_base_receipt_values(inv, state=state, blockers=blockers, backend="local"),
        qualification_ceiling="engineering_validation",
        **facts,
    )


def _authority(config: Any, *, profile: Any, commands: Any=(), store: Any=False) -> Any:
    # Explicit recipe authorization covers these two fixed worker kinds and
    # local archive writes. Bind the existing ticket model to the exact derived
    # command; keep the caller's expiry, caps and approval reference unchanged.
    if config.get("compute_authorized") is not True:
        raise ValueError("workflow_ml_explicit_compute_authorization_required")
    return AuthorizationTicketModel(
        authorization_ticket_id=config["authorization_ref"],
        approval_decision_ref=config["authorization_ref"],
        expires_at=config["authorization_expires_at"],
        side_effect_level=SideEffectLevel.P3 if store else SideEffectLevel.P4,
        allowed_actions=["object_store.write" if store else "run.execute"],
        allowed_commands=list(commands),
        runner_profile_refs=[profile],
        resource_limits=dict(config["resource_limits"]),
        target_environment="local",
        stop_conditions=[
            "Bounded ML recipe only; stop on failure or uncertain output; no automatic retry."
        ],
    ).model_dump(mode="json")


def _worker(inv: Any, config: Any, context: Any, directory: Any, inference: Any=False) -> Any:
    spec = dict(config["inference_worker" if inference else "training_worker"])
    spec["project_root"] = inv.project_root
    payload = dict(spec["payload"])
    if inference:
        publication = context["evaluate"]["publication"]
        document = _read(
            _path(Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]), publication["receipt_path"]),
            publication["receipt_sha256"],
        )
        inference_request = dict(payload["inference_request"])
        restoration = dict(inference_request["restoration_request"])
        if "handoff_receipt" in restoration:
            raise ValueError("workflow_ml_handoff_is_predecessor_output")
        restoration["handoff_receipt"] = document["handoff"]
        inference_request["restoration_request"] = restoration
        payload["inference_request"] = inference_request
    else:
        training = dict(payload["training_request"])
        if "manifest" in training:
            raise ValueError("workflow_ml_manifest_is_predecessor_output")
        training["manifest"] = context["training-manifest"]["manifest"]
        payload["training_request"] = training
    spec["payload"] = payload
    request = WorkerExecutionRequest.model_validate_json(json.dumps(spec))
    expected = (
        "random_forest_candidate_inference.v1" if inference else "random_forest_training_archive.v1"
    )
    if request.engine_id != "ml.default" or request.workload_kind != expected:
        raise ValueError("workflow_ml_worker_kind_mismatch")
    authorization = _authority(
        config, profile=request.runner_profile_id, commands=[worker_command_descriptor(request)]
    )
    request_path = directory / (inv.stage.stage_id + ".worker.json")
    authority_path = directory / (inv.stage.stage_id + ".authorization.json")
    write_new_bytes(request_path, _bytes(spec))
    write_new_bytes(authority_path, _bytes(authorization))
    # The portable launcher adds its package sources to sys.path in-process.
    # Reuse that exact installation for the child CLI, without assuming the
    # scientific interpreter has editable source packages installed globally.
    sources = sorted(str(path) for path in Path(__file__).parents[3].glob("*/src"))
    bootstrap = (
        "import sys; sys.path[:0]="
        + repr(sources)
        + "; from chem_compute_cli.main import app; app()"
    )
    return request, {
        "env_id": config["python_env_id"],
        "code": bootstrap,
        "args": [
            "worker",
            "execute",
            "--request-file",
            str(request_path),
            "--authorization-file",
            str(authority_path),
        ],
        "workdir": inv.project_root,
        "timeout_seconds": request.resources.max_walltime_minutes * 60,
    }


def _call(inv: Any, invoke: Any, server: Any, tool: Any, arguments: Any) -> Any:
    response = dict(
        invoke(
            _TOOL,
            {"server": server, "tool": tool, "arguments": arguments, "execution_mode": "assist"},
        )
    )
    directory = (
        Path(inv.project_root) / ".chem-compute" / "ml-recipe" / _digest(inv.workflow_id.encode())
    )
    write_new_bytes(directory / (inv.stage.stage_id + ".response.json"), _bytes(response))
    if response.get("call_status") != "ok" or not isinstance(response.get("result"), dict):
        raise ValueError("workflow_ml_domain_call_failed:" + str(response.get("error")))
    result = response["result"]
    if str(result.get("status") or "").lower() not in {"ok", "completed", "pass"} or result.get(
        "blockers"
    ):
        raise ValueError(
            "workflow_ml_domain_blocked:"
            + str(result.get("blockers") or result.get("status"))
            + ":"
            + str(result.get("message") or result.get("exception_type") or "")
        )
    return result


def _advance(inv: Any, invoke: Any) -> Any:
    root = Path(inv.project_root or "")
    if not root.is_absolute() or not root.is_dir():
        return _receipt(inv, "blocked", ("workflow_ml_project_required",))
    config = inv.arguments.get("request")
    if not isinstance(config, dict):
        return _receipt(inv, "blocked", ("workflow_ml_request_required",))
    # This finite combination performs synchronous local workers, validation
    # partition evaluation and one Top-K candidate (K=1). No synthetic fallback.
    if config.get("ranking", {}).get("top_k") != 1:
        return _receipt(inv, "blocked", ("workflow_ml_recipe_requires_top_k_one",))
    if not os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"):
        return _receipt(inv, "blocked", ("workflow_ml_evidence_root_required",))
    directory = _path(
        root, root / ".chem-compute" / "ml-recipe" / _digest(inv.workflow_id.encode())
    )
    context = {}
    if inv.stage.stage_id != "freeze":
        refs = _input_refs(inv)
        prior = OutputRef.model_validate(inv.arguments["previous"])
        if refs != (prior,):
            raise ValueError("workflow_ml_predecessor_ref_mismatch")
        saved = _read(_path(directory, local_reference_path(prior.ref_id)), prior.sha256)
        if saved["request_sha256"] != _payload_sha256(config):
            raise ValueError("workflow_ml_request_changed")
        context = saved["context"]
    directory.mkdir(parents=True, exist_ok=True)
    stage = inv.stage.stage_id
    result = _execute_stage(inv, invoke, config, context, directory)
    context[stage] = result
    document = {"request_sha256": _payload_sha256(config), "context": context}
    raw = _bytes(document)
    path = directory / (stage + ".json")
    write_new_bytes(path, raw)
    output = OutputRef(
        workflow_id=inv.workflow_id,
        recipe_id=inv.recipe_id,
        stage_id=stage,
        attempt_id=inv.attempt_id,
        ref_id=path.as_uri(),
        sha256=_digest(raw),
        media_type="application/vnd.chem-compute.ml-recipe-stage+json",
    )
    worker = stage in {"train", "infer"}
    return _receipt(
        inv,
        output_refs=(output,),
        checkpoint_ref=path.as_uri(),
        execution_requested=True,
        execution_performed=True,
        files_written=True,
        process_started=worker,
        execution_completed=worker,
        output_collected=True,
        integrity_passed=True,
        output_parsed=stage in {"evaluate", "import-predictions", "rank"},
    )


def _execute_stage(inv: Any, invoke: Any, config: Any, context: Any, directory: Any) -> Any:
    stage, root = inv.stage.stage_id, inv.project_root

    def call(server: Any, tool: Any, arguments: Any) -> Any:
        return _call(inv, invoke, server, tool, {**arguments, "project_root": root})

    if stage == "freeze":
        return call("ml-data", "ml_data_freeze_dataset", {"request": config["dataset"]})
    if stage == "prepare-inputs":
        request = dict(config["input_request"])
        if "dataset_snapshot" in request:
            raise ValueError("workflow_ml_snapshot_is_predecessor_output")
        request["dataset_snapshot"] = context["freeze"]["snapshot"]
        request["split_spec"] = context["freeze"]["split_spec"]
        return call("ml-train", "ml_train_prepare_inputs", {"request": request})
    if stage == "training-manifest":
        request = dict(config["manifest_request"])
        preparation = dict(request["training_preparation"])
        if "input_preview" in preparation:
            raise ValueError("workflow_ml_input_preview_is_predecessor_output")
        preparation["input_preview"] = context["prepare-inputs"]["preview"]
        request["training_preparation"] = preparation
        return call("ml-train", "ml_train_prepare_training_manifest", {"request": request})
    if stage in {"train", "infer"}:
        worker, arguments = _worker(inv, config, context, directory, stage == "infer")
        process = _call(inv, invoke, "local-runtime", "local_run_python_env", arguments)
        if process.get("exit_code") != 0:
            raise ValueError("workflow_ml_worker_failed_or_unknown_do_not_retry")
        path = (
            Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"])
            / "worker-runs"
            / _digest(worker.run_id.encode())
            / "artifact_bundle.json"
        )
        bundle = _read(_path(Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]), path))
        status = bundle["worker_execution_status"]
        if (
            status["request_sha256"] != worker_command_descriptor(worker).split()[-1]
            or status["task_exit_status"] != "returned"
        ):
            raise ValueError("workflow_ml_worker_identity_or_completion_mismatch")
        from chem_compute_core.contracts import ArtifactReceipt

        for item in bundle["artifacts"]:
            verify_artifact_file(ArtifactReceipt.model_validate(item))
        return {"bundle": bundle, "process": process, "request_sha256": status["request_sha256"]}
    if stage == "evaluate":
        artifact = context["train"]["bundle"]["artifacts"][0]
        request = dict(config["publication_request"])
        write = dict(request["archive_write_request"])
        write["object_key"] = "ml/training-archives/" + artifact["sha256"] + ".json"
        write["authorization_ticket"] = _authority(
            config, profile=write["profile"]["profile_id"], store=True
        )
        request["archive_write_request"] = write
        return call(
            "ml-train",
            "ml_train_publish_training_archive",
            {
                "request": request,
                "archive_path": str(local_reference_path(artifact["uri"])),
                "archive_sha256": artifact["sha256"],
                "operation_dir": str(directory / "validation-publication"),
            },
        )
    if stage == "import-predictions":
        artifacts = {a["role"]: a for a in context["infer"]["bundle"]["artifacts"]}
        artifact = artifacts["ml_candidate_inference_receipt"]
        receipt = _read(local_reference_path(artifact["uri"]), artifact["sha256"])
        request = dict(receipt["request"])
        evaluation = request.pop("restoration_request")["handoff_receipt"]["request"][
            "validation_receipt"
        ]["evaluation"]
        for name in ("contract_version", "max_feature_values", "max_tree_prediction_values"):
            request.pop(name)
        request.update(evaluation_receipt=evaluation, prediction_artifact=artifacts["raw_output"])
        request["source_refs"] = [
            *request["source_refs"],
            receipt["receipt_sha256"],
            receipt["restoration_receipt"]["receipt_sha256"],
        ]
        return call(
            "ml-train",
            "ml_train_import_candidate_predictions",
            {
                "request": request,
                "artifact_read_root": os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"],
            },
        )
    if stage == "rank":
        imported = context["import-predictions"]["receipt"]
        publication = context["evaluate"]["publication"]
        handoff = _read(Path(publication["receipt_path"]), publication["receipt_sha256"])["handoff"]
        evaluation = dict(
            context["training-manifest"]["manifest"]["request"]["training_preparation"]
        )
        preview = handoff["training_preview"]
        evaluation.update(
            model_output_contract=preview["model_output_contract"],
            metric_results=preview["metric_results"],
            prediction_evaluation=handoff["request"]["validation_receipt"]["evaluation"],
        )
        ranking = dict(config["ranking"])
        if {"benchmark_payload", "candidate_predictions", "training_preview"} & ranking.keys():
            raise ValueError("workflow_ml_scores_are_predecessor_outputs")
        ranking.update(
            candidate_pool_ref=imported["request"]["candidate_pool_ref"],
            benchmark_payload=context["import-predictions"]["benchmark_payload"],
            candidate_predictions=imported,
        )
        request = {
            "request": ranking,
            "evaluation_request": evaluation,
            "artifact_read_root": os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"],
        }
        result = call("ml-train", "ml_train_rank_candidates", request)
        return {**result, "ranking_request": request}
    if stage == "enqueue-candidate":
        ranked = context["rank"]
        proposals = ranked["snapshot"]["bridge"]["campaign_task_proposals"]
        if len(proposals) != 1:
            raise ValueError("workflow_ml_expected_one_selected_proposal")
        request = dict(config["candidate_queue"])
        request.update(
            ranking_request=ranked["ranking_request"],
            snapshot_sha256=ranked["snapshot_sha256"],
            proposal_id=proposals[0]["proposal_id"],
        )
        return call("ml-train", "ml_train_enqueue_candidate", request)
    if stage == "prepare-vasp":
        ranked, queued = context["rank"], context["enqueue-candidate"]
        proposal = ranked["snapshot"]["bridge"]["campaign_task_proposals"][0]
        imported = ranked["snapshot"]["request"]["candidate_predictions"]
        selected = next(
            item
            for item in imported["candidate_scores"]
            if item["candidate_ref"] == proposal["candidate_ref"]
        )
        structures = [
            selected["identity_refs"][column]
            for column in imported["request"]["label_identity_spec"]["structure_columns"]
        ]
        request = {
            "snapshot": ranked["snapshot"],
            "snapshot_sha256": ranked["snapshot_sha256"],
            "queue_database_path": config["candidate_queue"]["queue_database_path"],
            "task_id": queued["task"]["spec"]["task_id"],
            "task_sha256": queued["task_sha256"],
            "structure_requests": {ref: config["structure_requests"][ref] for ref in structures},
            "artifact_read_root": os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"],
        }
        return call("ml-train", "ml_train_prepare_vasp_candidate", request)
    if stage == "plan-states":
        prepared = context["prepare-vasp"]
        return call(
            "ml-train",
            "ml_train_plan_vasp_states",
            {
                "preparation_request": {
                    k: v for k, v in prepared["replay_request"].items() if k != "project_root"
                },
                "state_assignments": {
                    ref: item
                    for ref, item in config["state_assignments"].items()
                    if item["structure_identity_ref"] in prepared["preparation"]["structure_inputs"]
                },
                "resource_budget": config["state_resource_budget"],
            },
        )
    if stage == "enqueue-states":
        return call(
            "ml-train",
            "ml_train_enqueue_vasp_states",
            {
                "plan_request": {
                    k: v
                    for k, v in context["plan-states"]["replay_request"].items()
                    if k != "project_root"
                },
            },
        )
    raise ValueError("workflow_ml_stage_not_registered")
