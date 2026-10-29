"""Planned state inputs must agree with revalidated collection before feedback."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_collected_input_binding_mcp import HELPERS
from test_collected_input_binding_mcp import bound_feedback as bound_feedback
from test_ml_collected_feedback_mcp import _call, _mutate_task
from test_ml_collected_feedback_mcp import collected_feedback_case as collected_feedback_case
from test_ml_feedback_mcp import _files

import chem_compute_ml as ml
from chem_compute_campaign import compile_ml_candidate_state_plan
from chem_compute_core import (
    QueueTaskRecord,
    QueueTaskState,
    RunnerQueueState,
    SqliteQueueConsumer,
)
from chem_compute_vasp import (
    VaspDailyInputRenderingRequest,
    modeling,
    render_daily_vasp_input_bundle,
)


@pytest.fixture
def prepared_feedback(tmp_path, bound_feedback):
    arguments, receipts = bound_feedback
    queue = SqliteQueueConsumer(database_path=arguments["queue_database_path"])
    old = queue.get_task(next(iter(arguments["label_task_bindings"])))
    # Synthetic pre-completion observation. No real runner or product enqueue.
    parent = QueueTaskRecord(
        spec=old.spec, state=QueueTaskState.PENDING, state_updated_at=old.state_updated_at
    )
    lineage = parent.spec.task_payload["prediction_provenance"]
    resources = {
        "max_cpus": 1,
        "max_nodes": 1,
        "max_gpus": 0,
        "max_walltime_minutes": 2,
        "max_storage_gb": 0.5,
    }
    preparation = {
        "schema_version": "chem.compute.ml.vasp-candidate-preparation.v1",
        "execution_mode": "assist",
        "task_id": parent.spec.task_id,
        "task_sha256": sha(parent.model_dump(mode="json")),
        "candidate_ref": parent.spec.task_payload["candidate_ref"],
        "proposal_id": parent.spec.task_payload["proposal_id"],
        "prediction_provenance": lineage,
        "reaction_edge_ref": arguments["collected_reactions"][0]["request"]["edge_ref"],
        "label_identity_spec": lineage["candidate_prediction_binding"]["label_identity_spec"],
        "structure_inputs": {
            r.state.structure_identity_ref: {
                "render_receipt": r.request.input_binding.receipt.model_dump(mode="json"),
                "receipt_sha256": r.request.input_binding.receipt_sha256,
            }
            for r in receipts
        },
        "runner_dispatch_permitted": False,
        "filesystem_materialized": False,
        "qualification_ceiling": "engineering_validation",
    }
    plan = compile_ml_candidate_state_plan(
        parent_task=parent,
        preparation=preparation,
        state_assignments={
            r.state.state_ref: {
                "structure_identity_ref": r.state.structure_identity_ref,
                "resource_hints": resources,
            }
            for r in receipts
        },
        resource_budget={k: v * 2 for k, v in resources.items()},
        preparation_validator=lambda _: preparation,
    )
    specs = {s.task_payload["state_ref"]: s for s in plan.task_specs}
    updated = []
    for receipt in receipts:
        spec = specs[receipt.state.state_ref]
        raw = receipt.request.model_dump(mode="json")
        raw["task_id"] = spec.task_id
        rebound = modeling.bind_vasp_collected_energy_state(HELPERS["reviewed"](raw))
        updated.append(rebound)
        queue.enqueue_task(spec)
        queue.mark_dispatched(
            task_id=spec.task_id,
            run_id=rebound.request.run_id,
            runner_profile_ref=spec.runner_profile_ref,
        )
        queue.update_runner_state(task_id=spec.task_id, runner_state=RunnerQueueState.RUNNING)
        queue.mark_completed(
            task_id=spec.task_id, evidence_refs=rebound.request.required_file_artifact_ids
        )
    reaction = modeling.ElectrochemicalReactionRequest.model_validate_json(
        json.dumps(
            {
                **arguments["collected_reactions"][0]["request"],
                "states": [r.state.model_dump(mode="json") for r in updated],
            }
        )
    )
    label = modeling.derive_collected_electrochemical_reaction_label(
        reaction, energy_receipts=tuple(updated)
    )
    previous = ml.MlDatasetUpdateReceipt.model_validate_json(
        json.dumps(arguments["dataset_update"])
    )
    update = ml.append_electrochemical_labels(
        previous.base_snapshot,
        new_rows=({**label.as_dataset_row(), "split": "train"},),
        dataset_id="dataset.prepared-state.next",
        destination=tmp_path / "prepared-state-next.csv",
        source_refs=tuple(r.binding_id for r in updated),
    )
    arguments.update(
        dataset_update=update.model_dump(mode="json"),
        label_task_bindings={updated[0].request.task_id: label.input_sha256},
        collected_reactions=[
            {
                "request": reaction.model_dump(mode="json"),
                "energy_receipts": [r.model_dump(mode="json") for r in updated],
            }
        ],
    )
    return arguments, updated, plan


def test_collection_cannot_replace_the_fixed_state_input(tmp_path, prepared_feedback):
    arguments, receipts, _ = prepared_feedback
    source = receipts[1]

    def change(record):
        prepared = record["spec"]["task_payload"]["prepared_input"]
        # A completely valid alternative input, same task/structure/method.
        request = prepared["render_receipt"]["request"]
        request["incar_tags"]["ENCUT"] = 450
        other = render_daily_vasp_input_bundle(
            VaspDailyInputRenderingRequest.model_validate_json(json.dumps(request))
        )
        old = prepared["receipt_sha256"]
        prepared.update(
            render_receipt=other.model_dump(mode="json"),
            receipt_sha256=sha(other.model_dump(mode="json")),
        )
        refs = record["spec"]["evidence_refs"]
        refs.remove("vasp.daily-input-receipt." + old)
        refs.append("vasp.daily-input-receipt." + prepared["receipt_sha256"])

    _mutate_task(arguments["queue_database_path"], source.request.task_id, change)
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "blocked", response
    assert "plan" not in response["result"]


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_fixed_inputs_reach_the_next_round_and_replay(tmp_path, prepared_feedback, mode):
    arguments, receipts, compiled = prepared_feedback
    before = _files(tmp_path)
    response = _call(tmp_path, arguments, mode)
    assert response["result_status"] == "ok", response
    plan = response["result"]["plan"]
    bound = plan["result_bindings"][0]["prepared_state_task_bindings"]
    assert len(bound) == len(receipts) == 2
    assert {b["input_receipt_sha256"] for b in bound} == {
        r.request.input_binding.receipt_sha256 for r in receipts
    }
    assert {b["candidate_state_plan_id"] for b in bound} == {compiled.plan_id}
    assert {b["parent_task_id"] for b in bound} == {compiled.parent_task_id}
    assert {b["preparation_sha256"] for b in bound} == {compiled.preparation_sha256}
    assert _call(tmp_path, json.loads(json.dumps(arguments)), mode)["result"] == response["result"]
    assert _files(tmp_path) == before
    assert not plan["training_performed"] and not plan["runner_dispatch_permitted"]


@pytest.mark.parametrize(
    "change",
    [
        "state_ref",
        "structure_identity_ref",
        "parent_task_id",
        "candidate_state_plan_id",
        "preparation_sha256",
        "receipt_hash",
        "receipt_bytes",
        "receipt_missing",
        "receipt_extra",
        "no_kind",
        "wrong_kind",
        "no_markers",
        "evidence",
        "different_plan",
        "different_preparation",
    ],
)
def test_prepared_source_identity_drift_is_rejected(tmp_path, prepared_feedback, change):
    arguments, receipts, _ = prepared_feedback

    def mutate(record):
        payload = record["spec"]["task_payload"]
        if change in {"state_ref", "structure_identity_ref", "parent_task_id"}:
            payload[change] += ".other"
        elif change in {"candidate_state_plan_id", "preparation_sha256"}:
            payload[change] = "invalid"
        elif change == "receipt_hash":
            payload["prepared_input"]["receipt_sha256"] = "0" * 64
        elif change == "receipt_bytes":
            payload["prepared_input"]["render_receipt"]["request"]["render_id"] = "changed"
        elif change == "receipt_missing":
            payload.pop("prepared_input")
        elif change == "receipt_extra":
            payload["prepared_input"]["accepted"] = True
        elif change == "no_kind":
            payload.pop("task_kind")
        elif change == "wrong_kind":
            payload["task_kind"] = "ordinary"
        elif change == "no_markers":
            for key in (
                "task_kind",
                "parent_task_id",
                "candidate_state_plan_id",
                "state_ref",
                "structure_identity_ref",
                "preparation_sha256",
                "prepared_input",
            ):
                payload.pop(key)
            record["spec"]["evidence_refs"] = []
        elif change == "evidence":
            record["spec"]["evidence_refs"] = []
        elif change == "different_plan":
            old = payload["candidate_state_plan_id"]
            payload["candidate_state_plan_id"] = "ml-state-plan." + "0" * 64
            record["spec"]["evidence_refs"].remove(old)
            record["spec"]["evidence_refs"].append(payload["candidate_state_plan_id"])
        else:
            payload["preparation_sha256"] = "0" * 64

    _mutate_task(arguments["queue_database_path"], receipts[1].request.task_id, mutate)
    before = _files(tmp_path)
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "blocked", response
    assert "plan" not in response["result"]
    assert _files(tmp_path) == before


@pytest.mark.parametrize(
    "field",
    [
        "candidate_ref",
        "proposal_id",
        "selection_score",
        "uncertainty",
        "prediction_provenance",
        "prediction_provenance_sha256",
    ],
)
def test_each_state_keeps_the_same_candidate_origin(tmp_path, prepared_feedback, field):
    arguments, receipts, _ = prepared_feedback

    def mutate(record):
        payload = record["spec"]["task_payload"]
        if field in {"selection_score", "uncertainty"}:
            payload[field] += 0.25
        elif field == "prediction_provenance":
            payload[field]["model_artifact_ref"] = "different.model"
            payload["prediction_provenance_sha256"] = sha(payload[field])
        else:
            payload[field] = "different"

    _mutate_task(arguments["queue_database_path"], receipts[1].request.task_id, mutate)
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "blocked", response


def test_prepared_task_cannot_use_the_uncollected_feedback_path(tmp_path, prepared_feedback):
    from test_ml_feedback_mcp import _call as generic

    arguments, receipts, _ = prepared_feedback
    arguments.pop("collected_reactions")
    # Satisfy the old weak evidence check so the new boundary is decisive.
    refs = arguments["dataset_update"]["updated_snapshot"]["label_provenance"][-1][
        "energy_source_refs"
    ]
    _mutate_task(
        arguments["queue_database_path"],
        receipts[0].request.task_id,
        lambda r: r.update(produced_evidence_refs=list(refs)),
    )
    response = generic(tmp_path, arguments)
    assert response["result_status"] == "blocked", response
    assert "validated collected reactions" in response["result"]["message"]


def _replace_sources(tmp_path, arguments, receipts):
    reaction = modeling.ElectrochemicalReactionRequest.model_validate_json(
        json.dumps(
            {
                **arguments["collected_reactions"][0]["request"],
                "states": [r.state.model_dump(mode="json") for r in receipts],
            }
        )
    )
    label = modeling.derive_collected_electrochemical_reaction_label(
        reaction, energy_receipts=tuple(receipts)
    )
    old = ml.MlDatasetUpdateReceipt.model_validate_json(json.dumps(arguments["dataset_update"]))
    update = ml.append_electrochemical_labels(
        old.base_snapshot,
        new_rows=({**label.as_dataset_row(), "split": "train"},),
        dataset_id="dataset.changed-sources",
        destination=tmp_path / "changed-sources.csv",
        source_refs=tuple(r.binding_id for r in receipts),
    )
    arguments.update(
        dataset_update=update.model_dump(mode="json"),
        label_task_bindings={next(iter(arguments["label_task_bindings"])): label.input_sha256},
        collected_reactions=[
            {
                "request": reaction.model_dump(mode="json"),
                "energy_receipts": [r.model_dump(mode="json") for r in receipts],
            }
        ],
    )


def test_prepared_reaction_cannot_mix_a_legacy_state(tmp_path, prepared_feedback):
    arguments, receipts, _ = prepared_feedback
    raw = receipts[1].request.model_dump(mode="json")
    raw["task_id"] = "task.reference.product"
    receipts[1] = modeling.bind_vasp_collected_energy_state(HELPERS["reviewed"](raw))
    _replace_sources(tmp_path, arguments, receipts)
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "blocked", response
    assert "mix unprepared" in response["result"]["message"]


def test_prepared_task_requires_collection_input_binding(tmp_path, prepared_feedback):
    arguments, receipts, _ = prepared_feedback
    raw = receipts[1].request.model_dump(mode="json")
    raw.pop("input_binding")
    source = modeling.VaspCollectedEnergySource.model_validate_json(
        json.dumps(
            {
                k: v
                for k, v in raw.items()
                if k not in {"convergence_gate", "structure_identity_gate"}
            }
        )
    )
    refs = [
        source.task_id,
        source.run_id,
        source.collection_evidence_ref,
        source.execution_evidence_ref,
        source.method_profile_ref,
        *source.reference_state_refs,
        *source.file_artifact_ids.values(),
        modeling.vasp_collected_energy_review_ref(source),
        source.structure_identity_ref,
    ]
    for name in ("convergence_gate", "structure_identity_gate"):
        raw[name]["evidence_refs"] = refs
    receipts[1] = modeling.bind_vasp_collected_energy_state(
        modeling.VaspCollectedEnergyRequest.model_validate_json(json.dumps(raw))
    )
    _replace_sources(tmp_path, arguments, receipts)
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "blocked", response
    assert "fixed prepared state receipt" in response["result"]["message"]


def test_self_consistent_replacement_collection_is_rejected(tmp_path, prepared_feedback):
    from hashlib import sha256

    arguments, receipts, _ = prepared_feedback
    raw = receipts[1].request.model_dump(mode="json")
    binding = raw["input_binding"]
    request = binding["receipt"]["request"]
    request["incar_tags"]["ENCUT"] = 450
    other = render_daily_vasp_input_bundle(
        VaspDailyInputRenderingRequest.model_validate_json(json.dumps(request))
    )
    binding.update(
        receipt=other.model_dump(mode="json"), receipt_sha256=sha(other.model_dump(mode="json"))
    )
    data = next(f.content.encode() for f in other.rendered_files if f.relative_path == "INCAR")
    (Path(raw["output_directory"]) / "INCAR").write_bytes(data)
    artifact = next(
        a
        for a in raw["artifact_bundle"]["artifacts"]
        if a["artifact_id"] == binding["file_artifact_ids"]["INCAR"]
    )
    artifact.update(sha256=sha256(data).hexdigest(), byte_size=len(data))
    receipts[1] = modeling.bind_vasp_collected_energy_state(HELPERS["reviewed"](raw))
    _replace_sources(tmp_path, arguments, receipts)
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "blocked", response
    assert "fixed prepared state receipt" in response["result"]["message"]


def _round_request(arguments, response):
    from test_ml_training_preview_mcp import _evaluation_request

    snapshot = ml.DatasetSnapshot.model_validate_json(
        json.dumps(arguments["dataset_update"]["updated_snapshot"])
    )
    recipe = snapshot.feature_recipe
    training = _evaluation_request({})
    for key in ("input_preview", "metric_results"):
        training.pop(key)
    training["resource_profile"]["max_train_rows"] = 3
    training["model_output_contract"].update(
        target_column=recipe.target_column, feature_columns=list(recipe.feature_columns)
    )
    return {
        "feedback_request": arguments,
        "plan": response["result"]["plan"],
        "plan_sha256": response["result"]["plan_sha256"],
        "input_request": {
            "request_id": "inputs.prepared-state.next",
            "task_family_decision": "active_learning",
            "method_profile_ref": "method.ml.fixture",
            "method_profile_sha256": "a" * 64,
            "target_spec": {"column": recipe.target_column},
            "feature_spec": {"columns": list(recipe.feature_columns)},
            "split_spec": snapshot.split_spec,
            "benchmark_suite_ref": "benchmark.fixture",
            "source_refs": ["source.synthetic"],
        },
        "training_spec": training,
    }


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_prepared_feedback_reaches_next_preparation_in_fresh_source_process(
    tmp_path, prepared_feedback, mode
):
    from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
    from test_ml_round_preparation_mcp import _call as prepare

    arguments, _, _ = prepared_feedback
    response = _call(tmp_path, arguments, mode)
    assert response["result_status"] == "ok", response
    request = _round_request(arguments, response)
    before = _files(tmp_path)
    result = prepare(tmp_path, request, mode)
    assert result["result_status"] == "ok", result
    replay = json.loads(json.dumps(result["result"]["replay_request"]))
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": mode,
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        restored = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_prepare_collected_next_round",
                "execution_mode": mode,
                "arguments": replay,
            },
        )
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert restored["result_status"] == "ok", restored
    assert restored["result"] == result["result"]
    assert not result["result"]["training_executed"]
    assert _files(tmp_path) == before


@pytest.mark.parametrize("change", ["fixed_input", "binding", "drop_binding"])
def test_next_preparation_rejects_input_or_saved_binding_drift(tmp_path, prepared_feedback, change):
    from test_ml_round_preparation_mcp import _call as prepare

    arguments, receipts, _ = prepared_feedback
    request = _round_request(arguments, _call(tmp_path, arguments))
    if change == "fixed_input":
        _mutate_task(
            arguments["queue_database_path"],
            receipts[1].request.task_id,
            lambda r: r["spec"]["task_payload"]["prepared_input"].update(receipt_sha256="0" * 64),
        )
    else:
        binding = request["plan"]["result_bindings"][0]
        if change == "binding":
            binding["prepared_state_task_bindings"][0]["input_receipt_sha256"] = "0" * 64
        else:
            binding.pop("prepared_state_task_bindings")
        request["plan_sha256"] = sha(request["plan"])
    response = prepare(tmp_path, request)
    assert response["result_status"] == "blocked", response
    assert "training_preparation" not in response["result"]


def test_feedback_only_observes_existing_sources(tmp_path, prepared_feedback, monkeypatch):
    import subprocess

    arguments, _, _ = prepared_feedback

    def fail(*args, **kwargs):
        pytest.fail("feedback attempted queue mutation or process execution")

    for name in ("enqueue_task", "mark_dispatched", "mark_completed", "update_runner_state"):
        monkeypatch.setattr(SqliteQueueConsumer, name, fail)
    for name in ("run", "Popen"):
        monkeypatch.setattr(subprocess, name, fail)
    before = _files(tmp_path)
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "ok", response
    assert _files(tmp_path) == before


def test_repeated_structure_cannot_invent_an_extra_planned_state(tmp_path, prepared_feedback):
    from chem_compute_core import QueueTaskSpec

    arguments, receipts, plan = prepared_feedback
    source = receipts[1]
    raw = source.request.model_dump(mode="json")
    state = source.state.state_ref + ".extra"
    task_id = plan.parent_task_id + ".state." + sha({"state_ref": state})
    raw.update(state_ref=state, task_id=task_id)
    extra = modeling.bind_vasp_collected_energy_state(HELPERS["reviewed"](raw))
    original = next(s for s in plan.task_specs if s.task_id == source.request.task_id)
    spec = original.model_dump(mode="json")
    spec.update(task_id=task_id, node_id=original.node_id + ".extra")
    spec["task_payload"]["state_ref"] = state
    queue = SqliteQueueConsumer(database_path=arguments["queue_database_path"])
    queue.enqueue_task(QueueTaskSpec.model_validate_json(json.dumps(spec)))
    queue.mark_dispatched(
        task_id=task_id,
        run_id=source.request.run_id,
        runner_profile_ref=original.runner_profile_ref,
    )
    queue.update_runner_state(task_id=task_id, runner_state=RunnerQueueState.RUNNING)
    queue.mark_completed(task_id=task_id, evidence_refs=extra.request.required_file_artifact_ids)
    arguments["collected_reactions"][0]["request"]["stoichiometry"][state] = 1.0
    _replace_sources(tmp_path, arguments, [*receipts, extra])
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "blocked", response
    assert "one state per prepared structure" in response["result"]["message"]
