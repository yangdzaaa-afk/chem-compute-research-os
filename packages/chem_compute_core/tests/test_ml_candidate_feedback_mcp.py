"""Synthetic candidate file -> durable queue -> validated electrochemical feedback."""

from __future__ import annotations

import csv
import io
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_feedback_mcp import _call, _files, _mutate_record
from test_project_mcp_router import load_chem_mcp_server

import chem_compute_ml as ml
from chem_compute_campaign import bind_ml_campaign_proposal_to_queue, plan_ml_campaign_next_round
from chem_compute_core import (
    DomainRef,
    RunnerQueueState,
    SqliteQueueConsumer,
    read_sqlite_queue_tasks,
)
from chem_compute_ops import SqliteDurableStateStore


@pytest.fixture
def candidate_feedback_case(tmp_path):
    tests = Path(__file__).parents[2] / "chem_compute_ml/tests"
    candidates = runpy.run_path(str(tests / "test_candidate_predictions.py"))
    electrochem = runpy.run_path(str(tests / "test_electrochemical_dataset.py"))
    helpers = candidates["HELPERS"]
    request, predictions, daily = candidates["candidate_case"](tmp_path)
    rows = [electrochem["_row"](f"edge.base.{i}") for i in range(4)]
    rows[2]["split"], rows[3]["split"] = "validation", "test"
    freeze = electrochem["_request"](tmp_path, rows)
    freeze = freeze.model_copy(
        update={
            "split_strategy": freeze.split_strategy.model_copy(
                update={"group_columns": ("reaction_edge_ref", "structure_identity_refs")}
            )
        }
    )
    base = ml.freeze_dataset_snapshot(freeze)
    recipe = base.feature_recipe
    evaluation_request = request["evaluation_receipt"]["request"]
    evaluation_request["dataset_snapshot"] = base.model_dump(mode="json")
    path = Path(evaluation_request["prediction_artifact"]["uri"])
    evaluation_payload = json.loads(path.read_text())
    evaluation_payload.update(
        dataset_ref=base.dataset_id,
        dataset_content_hash=base.content_hash,
        dataset_validation_sha256=sha(base.model_dump(mode="json")),
        feature_recipe_ref=recipe.recipe_id,
        feature_recipe_sha256=sha(recipe.model_dump(mode="json")),
        target_column=recipe.target_column,
        predictions=[
            {"row_sha256": sha(row), "prediction": float(row[recipe.target_column]) + 0.5}
            for row in csv.DictReader(io.StringIO(Path(freeze.source_path).read_text()))
            if row["split"] == "validation"
        ],
    )
    helpers["_rewrite"](evaluation_request, evaluation_payload)
    evaluation = helpers["_evaluate"](evaluation_request)
    request["evaluation_receipt"] = evaluation.model_dump(mode="json")
    spec = {
        "contract_version": "chem_compute_ml.candidate_label_identity.v1",
        "reaction_column": "reaction",
        "structure_columns": ["initial", "final"],
    }
    request.update(identity_columns=["reaction", "initial", "final"], label_identity_spec=spec)
    pool = tmp_path / "pool.csv"
    pool.write_text(
        "candidate_ref,reaction,initial,final,potential_v,ph\n"
        "candidate.independent,edge.next,structure.edge.next.reactant,structure.edge.next.product,0,0\n"
    )
    request["pool_artifact"] = helpers["_artifact"](pool, "pool.fixture.csv", "input", "run.pool")
    predictions.update(
        pool_sha256=request["pool_artifact"]["sha256"],
        evaluation_receipt_sha256=evaluation.receipt_sha256,
        dataset_ref=base.dataset_id,
        dataset_content_hash=base.content_hash,
        dataset_validation_sha256=sha(base.model_dump(mode="json")),
        feature_recipe_ref=recipe.recipe_id,
        feature_recipe_sha256=sha(recipe.model_dump(mode="json")),
        target_column=recipe.target_column,
        identity_columns=request["identity_columns"],
        label_identity_spec=spec,
        predictions=[
            {
                "candidate_ref": "candidate.independent",
                "candidate_row_sha256": sha(next(csv.DictReader(io.StringIO(pool.read_text())))),
                "prediction": 1.5,
                "score": 0.9,
                "uncertainty": 0.2,
            }
        ],
    )
    candidates["rewrite_candidates"](request, predictions, tmp_path)
    imported = candidates["import_candidates"](request)
    daily.update(
        dataset_snapshot=base.model_dump(mode="json"),
        target_spec={"column": recipe.target_column},
        feature_spec={"columns": list(recipe.feature_columns)},
        split_spec=base.split_spec,
    )
    training = helpers["HELPERS"]["training_payload"](helpers["HELPERS"]["prepare_daily"](daily))
    training["model_output_contract"].update(
        target_column=recipe.target_column, feature_columns=list(recipe.feature_columns)
    )
    training.update(
        metrics=["mae", "rmse"],
        metric_results=evaluation.metric_results,
        metric_directions={},
        benchmark_metric_targets={},
        prediction_evaluation=evaluation.model_dump(mode="json"),
    )
    preview = helpers["HELPERS"]["compile_daily"](training)
    ranking = ml.MlActiveLearningBridgeRequest.model_validate_json(
        json.dumps(
            {
                "request_id": "ranking.feedback",
                "training_preview": preview.model_dump(mode="json"),
                "candidate_pool_ref": request["candidate_pool_ref"],
                "benchmark_payload": imported.benchmark_payload,
                "acquisition_function": request["acquisition_function"],
                "top_k": 1,
                "selection_criteria": [
                    {
                        "criterion_id": "criterion.fixture",
                        "acquisition_function": request["acquisition_function"],
                        "score_field": "score",
                        "uncertainty_field": "uncertainty",
                        "direction": "descending",
                        "evidence_refs": [imported.receipt_sha256],
                        "rationale": "synthetic transferred scores",
                    }
                ],
                "candidate_predictions": imported.model_dump(mode="json"),
                "source_refs": ["source.synthetic"],
            }
        )
    )
    store = SqliteDurableStateStore(database_path=tmp_path / "ranking.sqlite")
    from datetime import UTC, datetime

    bridge = ml.persist_ml_active_learning_bridge(
        ranking, state_store=store, recorded_at=datetime.now(UTC)
    )
    assert ml.read_ml_active_learning_bridge(ranking.request_id, state_store=store) == bridge
    database = tmp_path / "queue.sqlite"
    queue = SqliteQueueConsumer(database_path=database)
    task = bind_ml_campaign_proposal_to_queue(
        proposal=bridge.campaign_task_proposals[0],
        campaign_id="campaign.fixture",
        graph_id="graph.fixture",
        queue_consumer=queue,
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
        engine_family="vasp",
        runner_profile_ref="runner.fixture",
    )
    queue.mark_dispatched(
        task_id=task.spec.task_id, run_id="run.fixture", runner_profile_ref="runner.fixture"
    )
    queue.update_runner_state(task_id=task.spec.task_id, runner_state=RunnerQueueState.RUNNING)
    queue.mark_completed(
        task_id=task.spec.task_id,
        evidence_refs=("artifact.edge.next.reactant", "artifact.edge.next.product"),
    )
    update = ml.append_electrochemical_labels(
        base,
        new_rows=(electrochem["_row"]("edge.next"),),
        dataset_id="dataset.next.fixture",
        destination=tmp_path / "next.csv",
        source_refs=("artifact.edge.next.reactant", "artifact.edge.next.product"),
    )
    arguments = {
        "queue_database_path": str(database),
        "round_id": "round.next.fixture",
        "campaign_id": "campaign.fixture",
        "graph_id": "graph.fixture",
        "dataset_update": update.model_dump(mode="json"),
        "label_task_bindings": {task.spec.task_id: update.added_label_input_sha256[0]},
    }
    return arguments, imported, spec


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_independent_candidate_from_files_to_completed_feedback(
    tmp_path, candidate_feedback_case, mode
):
    arguments, imported, spec = candidate_feedback_case
    task_id = next(iter(arguments["label_task_bindings"]))
    queued = read_sqlite_queue_tasks(
        database_path=arguments["queue_database_path"], task_ids=(task_id,)
    )[0]
    lineage = queued.spec.task_payload["prediction_provenance"]
    assert lineage["candidate_prediction_binding_required"] is True
    assert ml.MlPredictionProvenance.model_validate_json(json.dumps(lineage)) == (
        ml.MlPredictionProvenance.model_validate(lineage)
    )
    before = _files(tmp_path)
    result = _call(tmp_path, arguments, mode=mode)
    assert result["result_status"] == "ok", result
    binding = result["result"]["plan"]["result_bindings"][0]
    assert binding["candidate_ref"] == "candidate.independent"
    match = binding["candidate_label_identity"]
    assert match["spec"] == spec
    assert match["reaction_edge_ref"] == "edge.next"
    assert match["structure_identity_refs"] == [
        "structure.edge.next.product",
        "structure.edge.next.reactant",
    ]
    assert match["candidate_prediction_receipt_sha256"] == imported.receipt_sha256
    assert _call(tmp_path, arguments, mode=mode)["result"] == result["result"]
    assert _files(tmp_path) == before


@pytest.mark.parametrize(
    "failure",
    [
        "missing_roles",
        "null_roles",
        "roles_version",
        "roles_extra",
        "empty_structures",
        "roles_overlap",
        "column_type",
        "structure_type",
        "missing_identity",
        "reaction",
        "structure",
        "subset",
        "extra_structure",
        "duplicate_structure",
        "swap_roles",
        "whitespace",
        "candidate",
        "evaluation_receipt",
        "score",
        "uncertainty",
        "boolean_score",
        "record_score",
        "overflow_score",
        "negative_uncertainty",
        "binding_version",
        "null_binding",
        "binding_erasure",
        "binding_not_required",
        "binding_requirement_type",
        "receipt_digest",
        "row_digest",
        "provenance_hash",
        "lineage",
        "fallback_collision",
        "model_binding",
        "incomplete",
        "no_run",
        "evidence",
        "campaign",
        "graph",
    ],
)
def test_candidate_feedback_rejects_identity_and_source_drift(
    tmp_path, candidate_feedback_case, failure
):
    arguments, _, _ = candidate_feedback_case

    def mutate(record):
        payload = record["spec"]["task_payload"]
        lineage = payload["prediction_provenance"]
        binding = lineage["candidate_prediction_binding"]
        spec = binding["label_identity_spec"]
        candidate = binding["candidate"]
        ids = candidate["identity_refs"]
        if failure == "missing_roles":
            binding.pop("label_identity_spec")
        elif failure == "null_roles":
            binding["label_identity_spec"] = None
        elif failure == "roles_version":
            spec["contract_version"] = "unknown"
        elif failure == "roles_extra":
            spec["extra"] = True
        elif failure == "empty_structures":
            spec["structure_columns"] = []
        elif failure == "roles_overlap":
            spec["reaction_column"] = "initial"
        elif failure == "column_type":
            spec["reaction_column"] = []
        elif failure == "structure_type":
            spec["structure_columns"] = [None]
        elif failure == "missing_identity":
            ids.pop("initial")
        elif failure == "reaction":
            ids["reaction"] = "edge.other"
        elif failure == "structure":
            ids["final"] = "structure.wrong"
        elif failure == "subset":
            spec["structure_columns"] = ["initial"]
        elif failure == "extra_structure":
            spec["structure_columns"].append("extra")
            ids["extra"] = "structure.unexpected"
        elif failure == "duplicate_structure":
            ids["final"] = ids["initial"]
        elif failure == "swap_roles":
            spec.update(reaction_column="initial", structure_columns=["reaction", "final"])
        elif failure == "whitespace":
            ids["initial"] += " "
        elif failure == "candidate":
            candidate["candidate_ref"] = "wrong.candidate"
        elif failure == "evaluation_receipt":
            binding["evaluation_receipt_sha256"] = "f" * 64
        elif failure == "score":
            payload["selection_score"] = 0.99
        elif failure == "uncertainty":
            payload["uncertainty"] = 0.99
        elif failure == "boolean_score":
            payload["selection_score"] = True
            candidate["score"] = 1.0
        elif failure == "record_score":
            candidate["score"] = "0.9"
        elif failure == "overflow_score":
            payload["selection_score"] = candidate["score"] = 10**400
        elif failure == "negative_uncertainty":
            payload["uncertainty"] = candidate["uncertainty"] = -0.1
        elif failure == "binding_version":
            binding["contract_version"] = "unknown"
        elif failure == "null_binding":
            lineage["candidate_prediction_binding"] = None
        elif failure == "binding_erasure":
            lineage.pop("candidate_prediction_binding")
            # The old fallback accepts candidate IDs that equal a reaction or
            # structure identity. Keep the imported prediction sources while
            # emulating a saved proposal whose nested binding was lost.
            payload["candidate_ref"] = "edge.next"
        elif failure == "binding_not_required":
            lineage["candidate_prediction_binding_required"] = False
        elif failure == "binding_requirement_type":
            lineage["candidate_prediction_binding_required"] = 1
        elif failure == "receipt_digest":
            binding["receipt_sha256"] = "wrong"
        elif failure == "row_digest":
            candidate["candidate_row_sha256"] = "wrong"
        elif failure == "provenance_hash":
            ids["initial"] = "structure.wrong"
            return
        elif failure == "lineage":
            lineage["dataset_ref"] = "dataset.wrong"
        elif failure == "fallback_collision":
            binding.pop("label_identity_spec")
            payload["candidate_ref"] = candidate["candidate_ref"] = "edge.next"
        elif failure == "model_binding":
            lineage["model_artifact_ref"] = "artifact.forged.model"
        elif failure == "incomplete":
            record.update(state="running", completed_at=None)
        elif failure == "no_run":
            record["run_id"] = None
        elif failure == "evidence":
            record["produced_evidence_refs"] = ["artifact.unrelated"]
        elif failure in {"campaign", "graph"}:
            record["spec"][failure + "_id"] = "wrong"
        payload["prediction_provenance_sha256"] = sha(lineage)

    _mutate_record(arguments["queue_database_path"], mutate)
    before = _files(tmp_path)
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "blocked", response
    assert "plan" not in response["result"]
    assert response["result"]["side_effects_executed"] is False
    assert _files(tmp_path) == before


def test_domain_feedback_uses_real_dataset_validation_and_recovers_plan(
    tmp_path, candidate_feedback_case
):
    arguments, _, _ = candidate_feedback_case
    database = arguments["queue_database_path"]
    reader = SimpleNamespace(
        get_task=lambda tid: read_sqlite_queue_tasks(database_path=database, task_ids=(tid,))[0]
    )
    kwargs = {k: v for k, v in arguments.items() if k != "queue_database_path"}
    before = _files(tmp_path)
    plan = plan_ml_campaign_next_round(
        **kwargs,
        queue_consumer=reader,
        dataset_update_validator=ml.validate_ml_dataset_update_receipt,
    )
    assert type(plan).model_validate_json(plan.model_dump_json()) == plan
    assert (
        plan_ml_campaign_next_round(
            **kwargs,
            queue_consumer=reader,
            dataset_update_validator=ml.validate_ml_dataset_update_receipt,
        )
        == plan
    )
    assert plan.training_performed is False
    assert plan.runner_dispatch_permitted is False
    assert _files(tmp_path) == before


def test_source_stdio_feedback_recovers_saved_candidate_identity(tmp_path, candidate_feedback_case):
    arguments, _, _ = candidate_feedback_case
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        response = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_plan_next_round",
                "execution_mode": "assist",
                "arguments": {"project_root": str(tmp_path), **arguments},
            },
            2,
        )
    finally:
        process.terminate()
        process.wait(timeout=15)
    result = response
    assert result["result_status"] == "ok", result
    assert result["result"]["plan"] == _call(tmp_path, arguments)["result"]["plan"]


def test_source_candidate_import_exposes_and_consumes_explicit_roles(
    tmp_path, candidate_feedback_case
):
    _, imported, spec = candidate_feedback_case
    server = load_chem_mcp_server()
    tool = server.build_tools("ml-train")["ml_train_import_candidate_predictions"]
    definition = tool.input_schema["$defs"]["MlCandidateLabelIdentitySpec"]
    assert definition["additionalProperties"] is False
    assert set(definition["required"]) == {"reaction_column", "structure_columns"}
    before = _files(tmp_path)
    response = server.chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": tool.name,
            "execution_mode": "assist",
            "arguments": {
                "project_root": str(tmp_path),
                "request": imported.request.model_dump(mode="json"),
            },
        }
    )
    assert response["result_status"] == "ok", response
    assert response["result"]["receipt"]["request"]["label_identity_spec"] == spec
    assert response["result"]["receipt"]["receipt_sha256"] == imported.receipt_sha256
    assert _files(tmp_path) == before
