"""Frozen next-round preparations consume supplied predictions, never a model."""

import copy
import csv
import json
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_feedback_mcp import _files
from test_ml_prediction_evaluation_mcp import FIXTURE, _call
from test_ml_round_preparation_mcp import _call as prepare_round
from test_ml_round_preparation_mcp import round_preparation_case as round_preparation_case

TOOL = "ml_train_evaluate_collected_next_round"


@pytest.fixture
def round_evaluation(tmp_path, round_preparation_case):
    request = round_preparation_case
    spec = request["training_spec"]
    spec.update(
        metrics=["mae", "rmse"],
        metric_directions={"mae": "lower_is_better"},
        benchmark_metric_targets={"mae": 0.25},
    )
    return request


def _prediction(project, preparation):
    training = preparation["training_preparation"]
    snapshot = training["input_preview"]["dataset_snapshot"]
    recipe = snapshot["feature_recipe"]
    model_path = project / "next-model.bin"
    model_path.write_bytes(b"synthetic opaque next-round model; never deserialize")
    model = FIXTURE["_artifact"](
        model_path,
        training["model_output_contract"]["model_artifact_ref"],
        "model",
        "run.train.next",
    )
    with Path(snapshot["source_hashes"][0]["source_path"]).open() as handle:
        rows = list(csv.DictReader(handle))
    payload = {
        "contract_version": "chem_compute_ml.row_predictions.v1",
        "dataset_ref": snapshot["dataset_id"],
        "dataset_content_hash": snapshot["content_hash"],
        "dataset_validation_sha256": FIXTURE["_sha"](snapshot),
        "feature_recipe_ref": recipe["recipe_id"],
        "feature_recipe_sha256": FIXTURE["_sha"](recipe),
        "target_column": recipe["target_column"],
        "model_artifact_ref": model["artifact_id"],
        "model_sha256": model["sha256"],
        "training_run_id": "run.train.next",
        "training_profile_ref": training["training_profile_ref"],
        "evaluation_run_id": "run.evaluate.next",
        "evaluation_profile_ref": "evaluation.next.v1",
        "split_name": "validation",
        "predictions": [
            {
                "row_sha256": FIXTURE["_sha"](row),
                "prediction": float(row[recipe["target_column"]]) + 0.1,
            }
            for row in rows
            if row[snapshot["split_strategy"]["split_column"]] == "validation"
        ],
    }
    path = project / "next-predictions.json"
    path.write_text(json.dumps(payload))
    return {
        "request_id": "evaluation.next",
        "prediction_artifact": FIXTURE["_artifact"](
            path, "predictions.next", "raw_output", "run.evaluate.next"
        ),
        "model_artifact": model,
        "training_run_id": payload["training_run_id"],
        "evaluation_run_id": payload["evaluation_run_id"],
        "evaluation_profile_ref": payload["evaluation_profile_ref"],
        "split_name": "validation",
        "max_prediction_bytes": 100_000,
        "max_model_bytes": 1000,
        "max_dataset_bytes": 100_000,
        "max_rows": 100,
        "source_refs": ["source.synthetic.next"],
    }, payload


def _arguments(project, request, mode="assist"):
    prepared = prepare_round(project, request, mode)
    assert prepared["result_status"] == "ok", prepared
    prediction, payload = _prediction(project, prepared["result"])
    replay = copy.deepcopy(prepared["result"]["replay_request"])
    replay.pop("project_root")
    return (
        {"preparation_request": replay, "prediction_spec": prediction},
        payload,
        prepared["result"],
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_fixed_round_preparation_drives_prediction_metrics_and_preview(
    tmp_path, round_evaluation, mode
):
    arguments, _, preparation = _arguments(tmp_path, round_evaluation, mode)
    before = _files(tmp_path)
    original = copy.deepcopy(arguments)
    response = _call(tmp_path, TOOL, arguments, mode)
    assert response["result_status"] == "ok", response
    result = response["result"]
    assert result["evaluation_sha256"] == sha(
        {
            key: result[key]
            for key in ("round_preparation", "receipt", "evaluation_request", "preview")
        }
    )
    assert result["round_preparation"] == preparation
    assert result["receipt"]["metric_results"]["mae"] == pytest.approx(0.1)
    assert result["receipt"]["metric_results"]["rmse"] == pytest.approx(0.1)
    request = result["evaluation_request"]
    assert request["input_preview"] == preparation["training_preparation"]["input_preview"]
    assert request["resource_profile"] == preparation["training_preparation"]["resource_profile"]
    assert request["prediction_evaluation"] == result["receipt"]
    assert preparation["preparation_id"] in request["source_refs"]
    assert preparation["preparation_id"] in result["receipt"]["source_refs"]
    assert not result["training_executed"] and not result["model_execution_verified"]
    replay = copy.deepcopy(result["replay_request"])
    replay.pop("project_root")
    assert _call(tmp_path, TOOL, replay, mode)["result"] == result
    assert arguments == original and _files(tmp_path) == before


def _rewrite(arguments, payload):
    spec = arguments["prediction_spec"]
    path = Path(spec["prediction_artifact"]["uri"])
    path.write_text(json.dumps(payload))
    spec["prediction_artifact"] = FIXTURE["_artifact"](
        path, "predictions.next", "raw_output", "run.evaluate.next"
    )


@pytest.mark.parametrize(
    "field",
    [
        "dataset_ref",
        "dataset_content_hash",
        "dataset_validation_sha256",
        "feature_recipe_ref",
        "feature_recipe_sha256",
        "target_column",
        "model_artifact_ref",
        "model_sha256",
        "training_run_id",
        "training_profile_ref",
        "evaluation_run_id",
        "split_name",
    ],
)
def test_original_prediction_context_cannot_be_rebound_after_rehash(
    tmp_path, round_evaluation, field
):
    arguments, payload, _ = _arguments(tmp_path, round_evaluation)
    payload[field] = "wrong"
    _rewrite(arguments, payload)
    before = _files(tmp_path)
    response = _call(tmp_path, TOOL, arguments)
    assert response["result_status"] == "blocked", response
    assert "receipt" not in response["result"] and _files(tmp_path) == before


@pytest.mark.parametrize(
    "change",
    [
        "model_identity",
        "model_bytes",
        "prediction_bytes",
        "rows",
        "row_identity",
        "budget",
        "nonfinite",
    ],
)
def test_model_and_complete_holdout_are_checked(tmp_path, round_evaluation, change):
    arguments, payload, _ = _arguments(tmp_path, round_evaluation)
    spec = arguments["prediction_spec"]
    if change == "model_identity":
        spec["model_artifact"]["artifact_id"] = "model.unprepared"
        payload["model_artifact_ref"] = "model.unprepared"
        _rewrite(arguments, payload)
    elif change in {"model_bytes", "prediction_bytes"}:
        field = "model_artifact" if change == "model_bytes" else "prediction_artifact"
        Path(spec[field]["uri"]).write_bytes(b"changed")
    elif change == "rows":
        payload["predictions"] = []
        _rewrite(arguments, payload)
    elif change == "row_identity":
        payload["predictions"][0]["row_sha256"] = "0" * 64
        _rewrite(arguments, payload)
    elif change == "budget":
        spec["max_prediction_bytes"] = 1
    else:
        payload["predictions"][0]["prediction"] = float("nan")
        _rewrite(arguments, payload)
    before = _files(tmp_path)
    response = _call(tmp_path, TOOL, arguments)
    assert response["result_status"] == "blocked", response
    assert "preview" not in response["result"] and _files(tmp_path) == before


@pytest.mark.parametrize(
    "field",
    [
        "dataset_snapshot",
        "training_profile_ref",
        "metric_names",
        "metric_results",
        "input_preview",
        "skip_validation",
        "test_split",
        "missing_pin",
    ],
)
def test_caller_cannot_replace_prepared_context_or_fake_metrics(tmp_path, round_evaluation, field):
    arguments, _, preparation = _arguments(tmp_path, round_evaluation)
    if field == "missing_pin":
        arguments["preparation_request"].pop("expected_preparation_sha256")
    elif field == "test_split":
        arguments["prediction_spec"]["split_name"] = "test"
    elif field == "dataset_snapshot":
        arguments["prediction_spec"][field] = preparation["training_preparation"]["input_preview"][
            field
        ]
    else:
        arguments["prediction_spec"][field] = {} if field == "metric_results" else "untrusted"
    before = _files(tmp_path)
    response = _call(tmp_path, TOOL, arguments)
    assert response["result_status"] == "failed", response
    assert response["error"]["code"] == "schema_validation_failed"
    assert _files(tmp_path) == before


@pytest.mark.parametrize(
    "change",
    [
        "source_output",
        "queue_run",
        "queue_state",
        "dataset",
        "groups",
        "budget",
        "model_contract",
        "preparation_hash",
    ],
)
def test_fixed_round_is_revalidated_including_original_feedback(tmp_path, round_evaluation, change):
    arguments, _, _ = _arguments(tmp_path, round_evaluation)
    request = arguments["preparation_request"]
    feedback = request["feedback_request"]
    if change == "source_output":
        path = (
            Path(
                feedback["collected_reactions"][0]["energy_receipts"][0]["request"][
                    "output_directory"
                ]
            )
            / "OUTCAR"
        )
        path.write_bytes(path.read_bytes() + b"changed")
    elif change in {"queue_run", "queue_state"}:
        _mutate_task(
            feedback["queue_database_path"],
            next(iter(feedback["label_task_bindings"])),
            lambda row: row.update(
                **({"run_id": "other.run"} if change == "queue_run" else {"state": "failed"})
            ),
        )
    elif change == "dataset":
        Path(
            feedback["dataset_update"]["updated_snapshot"]["source_hashes"][0]["source_path"]
        ).write_bytes(b"changed")
    elif change == "groups":
        request["input_request"]["split_spec"]["group_columns"] = []
    elif change == "budget":
        request["training_spec"]["resource_profile"]["cpu_cores"] = 2
    elif change == "model_contract":
        request["training_spec"]["model_output_contract"]["model_artifact_ref"] = "changed.model"
    else:
        request["expected_preparation_sha256"] = "0" * 64
    before = _files(tmp_path)
    response = _call(tmp_path, TOOL, arguments)
    assert response["result_status"] == "blocked", response
    assert "preview" not in response["result"] and _files(tmp_path) == before


@pytest.mark.parametrize(
    "target",
    ["prediction", "model", "base", "updated", "state", "queue", "sidecar", "project_symlink"],
)
def test_every_path_is_admitted_before_domain_reads(
    tmp_path, round_evaluation, monkeypatch, target
):
    arguments, _, _ = _arguments(tmp_path, round_evaluation)
    feedback = arguments["preparation_request"]["feedback_request"]
    outside = tmp_path.parent / (tmp_path.name + ".outside")
    project = tmp_path
    if target in {"prediction", "model"}:
        arguments["prediction_spec"][target + "_artifact"]["uri"] = str(outside)
    elif target in {"base", "updated"}:
        feedback["dataset_update"][target + "_snapshot"]["source_hashes"][0]["source_path"] = str(
            outside
        )
    elif target == "state":
        feedback["collected_reactions"][0]["energy_receipts"][0]["request"]["output_directory"] = (
            str(outside)
        )
    elif target == "queue":
        feedback["queue_database_path"] = str(outside)
    elif target == "sidecar":
        Path(feedback["queue_database_path"] + "-wal").symlink_to(outside)
    else:
        outside.symlink_to(tmp_path, target_is_directory=True)
        project = outside
    load_chem_mcp_server()
    from servers import (
        ml_collected_feedback,
        ml_feedback,
        ml_round_evaluation,
        ml_round_preparation,
    )

    def fail(*a, **kw):
        pytest.fail("domain read before every source path was admitted")

    monkeypatch.setattr(ml_collected_feedback, "validate_ml_dataset_update_receipt", fail)
    monkeypatch.setattr(ml_collected_feedback, "_validate_collected_reactions", fail)
    monkeypatch.setattr(ml_feedback, "read_sqlite_queue_tasks", fail)
    monkeypatch.setattr(ml_round_preparation, "prepare_ml_input_object_preview", fail)
    monkeypatch.setattr(ml_round_evaluation, "evaluate_ml_prediction_artifact", fail)
    response = _call(project, TOOL, arguments)
    assert response["result_status"] == "blocked", response
    assert response["result"]["readback_attempted"] is False


@pytest.mark.parametrize("change", ["hash", "source_ref", "prediction", "source_output"])
def test_replay_rederives_complete_evaluation_and_rereads_sources(
    tmp_path, round_evaluation, change
):
    arguments, payload, _ = _arguments(tmp_path, round_evaluation)
    first = _call(tmp_path, TOOL, arguments)
    assert first["result_status"] == "ok", first
    replay = first["result"]["replay_request"]
    replay.pop("project_root")
    if change == "hash":
        replay["expected_evaluation_sha256"] = "0" * 64
    elif change == "source_ref":
        replay["prediction_spec"]["source_refs"].append("different.source")
    elif change == "prediction":
        payload["predictions"][0]["prediction"] += 0.01
        _rewrite(replay, payload)
    else:
        source = replay["preparation_request"]["feedback_request"]["collected_reactions"][0][
            "energy_receipts"
        ][0]["request"]
        (Path(source["output_directory"]) / "OUTCAR").write_bytes(b"changed")
    before = _files(tmp_path)
    response = _call(tmp_path, TOOL, replay)
    assert response["result_status"] == "blocked", response
    assert "receipt" not in response["result"] and _files(tmp_path) == before


def test_interval_statistics_preserve_original_evaluator_and_replay(tmp_path, round_evaluation):
    arguments, payload, _ = _arguments(tmp_path, round_evaluation)
    spec = {
        "nominal_coverage": 0.9,
        "max_absolute_coverage_error": 0.15,
        "method_profile_ref": "method.synthetic-interval.v1",
        "uncertainty_profile_ref": "uncertainty.synthetic-interval.v1",
        "target_unit": "eV",
        "source_refs": ["source.synthetic-interval"],
    }
    arguments["prediction_spec"]["interval_spec"] = spec
    payload.update(contract_version="chem_compute_ml.row_predictions.v2", interval_spec=spec)
    for row in payload["predictions"]:
        row.update(lower_bound=row["prediction"] - 0.2, upper_bound=row["prediction"] + 0.2)
    _rewrite(arguments, payload)
    response = _call(tmp_path, TOOL, arguments)
    assert response["result_status"] == "ok", response
    result = response["result"]
    coverage = result["receipt"]["interval_coverage"]
    assert coverage["empirical_coverage"] == 1.0
    assert coverage["mean_interval_width"] == pytest.approx(0.4)
    assert "interval_calibration_evidence" in result and not result["uncertainty_calibrated"]
    original = _call(
        tmp_path, "ml_train_evaluate_predictions", {"request": result["receipt"]["request"]}
    )
    assert original["result"]["receipt"] == result["receipt"]
    assert (
        original["result"]["interval_calibration_evidence"]
        == result["interval_calibration_evidence"]
    )


def test_readonly_without_research_admission_queue_mutation_or_process(
    tmp_path, round_evaluation, monkeypatch
):
    arguments, _, _ = _arguments(tmp_path, round_evaluation)
    from servers import ml_train

    from chem_compute_core import SqliteQueueConsumer

    def fail(*a, **kw):
        pytest.fail("unexpected research admission, queue mutation or process")

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "_ensure_controlled_authority", fail)
    monkeypatch.setattr(load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", fail)
    monkeypatch.setattr(ml_train, "run_process", fail)
    for name in ("enqueue_task", "mark_dispatched", "mark_completed", "claim_task"):
        if hasattr(SqliteQueueConsumer, name):
            monkeypatch.setattr(SqliteQueueConsumer, name, fail)
    before = _files(tmp_path)
    result = _call(tmp_path, TOOL, arguments)
    assert result["result_status"] == "ok", result
    assert _files(tmp_path) == before


def test_source_process_discovers_and_recovers_complete_evaluation(tmp_path, round_evaluation):
    arguments, _, _ = _arguments(tmp_path, round_evaluation)
    first = _call(tmp_path, TOOL, arguments)
    assert first["result_status"] == "ok", first
    before = _files(tmp_path)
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
        listing = call_mcp_tool(process, "chem_compute_list_tools", {"server": "ml-train"}, 2)
        schema = next(t["inputSchema"] for t in listing["tools"] if t["name"] == TOOL)
        assert "dataset_snapshot" not in schema["properties"]["prediction_spec"]["properties"]
        response = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": TOOL,
                "arguments": first["result"]["replay_request"],
            },
            3,
        )
        assert response["result_status"] == "ok", response
        assert response["result"] == first["result"] and _files(tmp_path) == before
    finally:
        process.terminate()
        process.wait(timeout=15)


def test_controlled_route_rejects_before_handling_any_request(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_round_evaluation

    monkeypatch.setattr(ml_round_evaluation, "_schema", lambda: pytest.fail("request handled"))
    with execution_mode_scope("controlled"):
        result = ml_round_evaluation.ml_train_evaluate_collected_next_round({})
    assert result["blockers"] == ["ml_round_evaluation_daily_mode_required"]


def _rank(project, evaluated, mode):
    evaluation = evaluated["receipt"]
    original = evaluation["request"]
    snapshot = original["dataset_snapshot"]
    recipe = snapshot["feature_recipe"]
    pool = project / "next-pool.csv"
    with pool.open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "candidate_ref",
                "structure_ref",
                "reaction_ref",
                *recipe["feature_columns"],
            ],
        )
        writer.writeheader()
        for index in range(2):
            writer.writerow(
                {
                    "candidate_ref": f"candidate.next.{index}",
                    "structure_ref": f"structure.next.{index}",
                    "reaction_ref": f"reaction.next.{index}",
                    **{col: index + 1 for col in recipe["feature_columns"]},
                }
            )
    with pool.open() as handle:
        rows = list(csv.DictReader(handle))
    pool_artifact = FIXTURE["_artifact"](pool, "pool.next.csv", "input", "run.pool.next")
    request = {
        "request_id": "import.next",
        "evaluation_receipt": evaluation,
        "candidate_pool_ref": "pool.next",
        "benchmark_id": "benchmark.next",
        "pool_artifact": pool_artifact,
        "inference_run_id": "run.inference.next",
        "inference_profile_ref": "inference.next.v1",
        "uncertainty_profile_ref": "uncertainty.next.v1",
        "selection_profile_ref": "selection.next.v1",
        "acquisition_function": "expected_improvement",
        "target_unit": "eV",
        "score_unit": "eV",
        "identity_columns": ["structure_ref", "reaction_ref"],
        "max_pool_bytes": 100_000,
        "max_prediction_bytes": 100_000,
        "max_candidates": 10,
        "source_refs": [evaluated["evaluation_id"]],
    }
    payload = {
        "contract_version": "chem_compute_ml.candidate_predictions.v1",
        "candidate_pool_ref": request["candidate_pool_ref"],
        "benchmark_id": request["benchmark_id"],
        "pool_artifact_ref": pool_artifact["artifact_id"],
        "pool_sha256": pool_artifact["sha256"],
        "evaluation_receipt_sha256": evaluation["receipt_sha256"],
        "dataset_ref": snapshot["dataset_id"],
        "dataset_content_hash": snapshot["content_hash"],
        "dataset_validation_sha256": FIXTURE["_sha"](snapshot),
        "feature_recipe_ref": recipe["recipe_id"],
        "feature_recipe_sha256": FIXTURE["_sha"](recipe),
        "target_column": recipe["target_column"],
        "model_artifact_ref": original["model_artifact"]["artifact_id"],
        "model_sha256": original["model_artifact"]["sha256"],
        "training_run_id": original["training_run_id"],
        "training_profile_ref": original["training_profile_ref"],
        **{
            key: request[key]
            for key in (
                "inference_run_id",
                "inference_profile_ref",
                "uncertainty_profile_ref",
                "selection_profile_ref",
                "acquisition_function",
                "target_unit",
                "score_unit",
                "identity_columns",
            )
        },
        "uncertainty_kind": "standard_deviation",
        "predictions": [
            {
                "candidate_ref": row["candidate_ref"],
                "candidate_row_sha256": FIXTURE["_sha"](row),
                "prediction": -0.5 + index,
                "score": 0.9 - index * 0.1,
                "uncertainty": 0.2 + index * 0.1,
            }
            for index, row in enumerate(rows)
        ],
    }
    path = project / "next-candidate-predictions.json"
    path.write_text(json.dumps(payload))
    request["prediction_artifact"] = FIXTURE["_artifact"](
        path, "predictions.candidates.next", "raw_output", "run.inference.next"
    )
    before = _files(project)
    imported = _call(project, "ml_train_import_candidate_predictions", {"request": request}, mode)
    assert imported["result_status"] == "ok", imported
    imported = imported["result"]
    ranking = {
        "request_id": "rank.next",
        "candidate_pool_ref": request["candidate_pool_ref"],
        "benchmark_payload": imported["benchmark_payload"],
        "acquisition_function": "expected_improvement",
        "top_k": 2,
        "candidate_predictions": imported["receipt"],
        "source_refs": [evaluated["evaluation_id"]],
        "selection_criteria": [
            {
                "criterion_id": "criterion.next",
                "acquisition_function": "expected_improvement",
                "score_field": "score",
                "uncertainty_field": "uncertainty",
                "direction": "descending",
                "evidence_refs": [imported["receipt"]["receipt_sha256"]],
                "rationale": "synthetic imported scores",
            }
        ],
    }
    response = _call(
        project,
        "ml_train_rank_candidates",
        {"evaluation_request": evaluated["evaluation_request"], "request": ranking},
        mode,
    )
    assert response["result_status"] == "ok", response
    ranked = response["result"]
    restored = _call(
        project,
        "ml_train_validate_ranking",
        {"snapshot": ranked["snapshot"], "snapshot_sha256": ranked["snapshot_sha256"]},
        mode,
    )
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["snapshot"] == ranked["snapshot"]
    assert ranked["snapshot"]["bridge"]["ranked_candidate_refs"] == [
        "candidate.next.0",
        "candidate.next.1",
    ]
    training = ranked["snapshot"]["request"]["training_preview"]
    assert training["prediction_evaluation"]["request"]["dataset_snapshot"] == snapshot
    assert training["dataset_validation_sha256"] == FIXTURE["_sha"](snapshot)
    assert training["group_columns"] == snapshot["group_columns"]
    assert evaluated["round_preparation"]["preparation_id"] in training["source_refs"]
    assert evaluated["evaluation_id"] in ranked["snapshot"]["request"]["source_refs"]
    assert _files(project) == before


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_collected_update_through_next_round_evaluation_and_imported_ranking(
    tmp_path, round_evaluation, mode
):
    from test_ml_label_update_mcp import _call as data_call

    from chem_compute_ml import DatasetSnapshot

    old = round_evaluation["feedback_request"]
    request = {
        **{key: old[key] for key in ("queue_database_path", "round_id", "campaign_id", "graph_id")},
        "base_snapshot": old["dataset_update"]["base_snapshot"],
        "dataset_id": "dataset.next.import",
        "destination": str(tmp_path / "next-import" / "labels.csv"),
        "collected_reactions": old["collected_reactions"],
        "reaction_task_bindings": {
            r["request"]["request_id"]: next(iter(old["label_task_bindings"]))
            for r in old["collected_reactions"]
        },
        "label_splits": {r["request"]["request_id"]: "train" for r in old["collected_reactions"]},
    }
    prepared = data_call(
        tmp_path, "ml_data_prepare_collected_label_update", {"request": request}, mode
    )
    assert prepared["result_status"] == "ok", prepared
    updated = data_call(
        tmp_path,
        "ml_data_materialize_collected_label_update",
        prepared["result"]["replay_request"],
        mode,
    )
    assert updated["result_status"] == "ok", updated
    updated = updated["result"]
    round_evaluation.update(
        **{key: updated[key] for key in ("feedback_request", "plan", "plan_sha256")}
    )
    snapshot = DatasetSnapshot.model_validate_json(
        json.dumps(updated["dataset_update"]["updated_snapshot"])
    )
    round_evaluation["input_request"]["split_spec"] = snapshot.split_spec
    arguments, _, _ = _arguments(tmp_path, round_evaluation, mode)
    response = _call(tmp_path, TOOL, arguments, mode)
    assert response["result_status"] == "ok", response
    _rank(tmp_path, response["result"], mode)
