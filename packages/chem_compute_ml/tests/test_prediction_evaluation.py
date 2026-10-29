"""Only synthetic predictions and opaque model bytes; no estimator is executed."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

import chem_compute_ml as ml

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_daily_training_preview.py")))


def _sha(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _artifact(path, artifact_id, role, run_id):
    raw = path.read_bytes()
    return {
        "artifact_id": artifact_id,
        "uri": str(path),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "byte_size": len(raw),
        "media_type": "application/json" if role == "raw_output" else "application/octet-stream",
        "role": role,
        "producing_run_id": run_id,
    }


def _case(tmp_path, *, split="validation", targets=(3, -0.5, 2, 7)):
    daily = HELPERS["daily_input_payload"](tmp_path)
    old = ml.DatasetSnapshot.model_validate_json(json.dumps(daily["dataset_snapshot"]))
    path = tmp_path / "daily.csv"
    path.write_text(
        "structure_group,reaction_group,feature,target,split\n"
        "s1,r1,1,2,train\ns2,r2,2,3,train\n"
        + "".join(f"结构{i},r{i},3,{v},validation\n" for i, v in enumerate(targets, 3))
        + "test,rx-test,4,5,test\n",
        encoding="utf-8",
    )
    snapshot = ml.freeze_dataset_snapshot(
        ml.DatasetFreezeRequest(
            dataset_id=old.dataset_id,
            source_path=str(path),
            source_refs=old.source_refs,
            split_strategy=old.split_strategy,
            feature_recipe=old.feature_recipe,
        )
    )
    daily["dataset_snapshot"] = snapshot.model_dump(mode="json")
    daily["split_spec"] = snapshot.split_spec
    rows = list(csv.DictReader(io.StringIO(path.read_text())))
    model_path = tmp_path / "model.bin"
    model_path.write_bytes(b"opaque synthetic model; never deserialize")
    model = _artifact(model_path, "model.preview.fixture", "model", "run.train.fixture")
    payload = {
        "contract_version": "chem_compute_ml.row_predictions.v1",
        "dataset_ref": snapshot.dataset_id,
        "dataset_content_hash": snapshot.content_hash,
        "dataset_validation_sha256": _sha(snapshot.model_dump(mode="json")),
        "feature_recipe_ref": snapshot.feature_recipe.recipe_id,
        "feature_recipe_sha256": _sha(snapshot.feature_recipe.model_dump(mode="json")),
        "target_column": snapshot.feature_recipe.target_column,
        "model_artifact_ref": model["artifact_id"],
        "model_sha256": model["sha256"],
        "training_run_id": "run.train.fixture",
        "training_profile_ref": "training.fixture",
        "evaluation_run_id": "run.evaluate.fixture",
        "evaluation_profile_ref": "evaluation.fixture.v1",
        "split_name": split,
        "predictions": [
            {"row_sha256": _sha(row), "prediction": _fixture_prediction(row["target"])}
            for row in rows
            if row["split"] == split
        ],
    }
    prediction_path = tmp_path / "predictions.json"
    prediction_path.write_text(json.dumps(payload))
    request = {
        "request_id": "evaluation.fixture",
        "dataset_snapshot": snapshot.model_dump(mode="json"),
        "prediction_artifact": _artifact(
            prediction_path, "predictions.fixture", "raw_output", "run.evaluate.fixture"
        ),
        "model_artifact": model,
        "training_run_id": payload["training_run_id"],
        "training_profile_ref": payload["training_profile_ref"],
        "evaluation_run_id": payload["evaluation_run_id"],
        "evaluation_profile_ref": payload["evaluation_profile_ref"],
        "split_name": split,
        "metric_names": ["mae", "rmse"],
        "max_prediction_bytes": 100_000,
        "max_model_bytes": 1000,
        "max_dataset_bytes": 100_000,
        "max_rows": 100,
        "source_refs": ["source.synthetic"],
    }
    return request, payload, daily


def _fixture_prediction(target):
    try:
        return float(target) + 0.5
    except ValueError:
        return 0.0


def _evaluate(request):
    return ml.evaluate_ml_prediction_artifact(
        ml.MlPredictionEvaluationRequest.model_validate_json(json.dumps(request))
    )


def _rewrite(request, payload):
    path = Path(request["prediction_artifact"]["uri"])
    path.write_text(json.dumps(payload))
    request["prediction_artifact"] = _artifact(
        path, "predictions.fixture", "raw_output", "run.evaluate.fixture"
    )


def test_prediction_evaluation_entrypoint_is_available():
    assert callable(getattr(ml, "evaluate_ml_prediction_artifact", None)), (
        "missing frozen-row prediction evaluator; reported metrics cannot be rederived"
    )


@pytest.mark.parametrize("split", ["validation", "test"])
def test_recompute_and_complete_json_recovery_without_writes(tmp_path, split):
    request, payload, _ = _case(tmp_path, split=split)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    result = _evaluate(request)
    assert result.metric_results == {"mae": 0.5, "rmse": 0.5}
    assert result.row_sha256 == tuple(sorted(row["row_sha256"] for row in payload["predictions"]))
    assert result.model_execution_verified is False
    restored = ml.MlPredictionEvaluationReceipt.model_validate_json(result.model_dump_json())
    assert ml.validate_ml_prediction_evaluation_receipt(restored) == result
    assert before == {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}


def test_values_match_official_sklearn_single_output_oracle(tmp_path):
    metrics = pytest.importorskip("sklearn.metrics")
    request, payload, _ = _case(tmp_path)
    predicted = [2.5, 0, 2, 8]
    for row, prediction in zip(payload["predictions"], predicted, strict=True):
        row["prediction"] = prediction
    _rewrite(request, payload)
    result = _evaluate(request)
    assert result.metric_results["mae"] == metrics.mean_absolute_error([3, -0.5, 2, 7], predicted)
    assert result.metric_results["rmse"] == metrics.root_mean_squared_error(
        [3, -0.5, 2, 7], predicted
    )


@pytest.mark.parametrize("names", [["mae"], ["rmse"], ["rmse", "mae"]])
def test_explicit_metric_selection_and_zero_errors(tmp_path, names):
    request, payload, _ = _case(tmp_path)
    request["metric_names"] = names
    for row, target in zip(payload["predictions"], [3, -0.5, 2, 7], strict=True):
        row["prediction"] = target
    _rewrite(request, payload)
    assert _evaluate(request).metric_results == dict.fromkeys(names, 0.0)


def test_evaluator_reuses_full_group_and_snapshot_validation(tmp_path):
    request, _, _ = _case(tmp_path)
    request["dataset_snapshot"]["group_columns"] = []
    with pytest.raises(ValueError, match="snapshot"):
        _evaluate(request)


def test_unattached_preview_keeps_existing_serialized_shape(tmp_path):
    daily = HELPERS["daily_input_payload"](tmp_path)
    training = HELPERS["training_payload"](HELPERS["prepare_daily"](daily))
    result = HELPERS["compile_daily"](training)
    assert "prediction_evaluation" not in result.model_dump(mode="json")
    assert "prediction_evaluation" not in ml.MlTrainingEvaluationPreviewRequest.model_validate_json(
        json.dumps(training)
    ).model_dump(mode="json")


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
        "evaluation_profile_ref",
        "split_name",
        "contract_version",
    ],
)
def test_wrong_binding_rejected_even_after_rehashing_predictions(tmp_path, field):
    request, payload, _ = _case(tmp_path)
    payload[field] = "wrong"
    _rewrite(request, payload)
    with pytest.raises(ValueError):
        _evaluate(request)


@pytest.mark.parametrize(
    "change", ["missing", "duplicate", "extra", "train", "test", "ground_truth"]
)
def test_exact_holdout_rows_and_original_truth_required(tmp_path, change):
    request, payload, _ = _case(tmp_path)
    if change == "missing":
        payload["predictions"].pop()
    elif change == "duplicate":
        payload["predictions"].append(payload["predictions"][0])
    elif change == "extra":
        payload["predictions"].append({"row_sha256": "f" * 64, "prediction": 4})
    elif change in {"train", "test"}:
        rows = list(csv.DictReader(io.StringIO((tmp_path / "daily.csv").read_text())))
        payload["predictions"][0]["row_sha256"] = _sha(
            next(r for r in rows if r["split"] == change)
        )
    else:
        payload["predictions"][0]["ground_truth"] = 0
    _rewrite(request, payload)
    with pytest.raises(ValueError):
        _evaluate(request)


@pytest.mark.parametrize("bad", [True, "0.5", None, float("nan"), float("inf"), -float("inf")])
def test_prediction_must_be_finite_number(tmp_path, bad):
    request, payload, _ = _case(tmp_path)
    payload["predictions"][0]["prediction"] = bad
    _rewrite(request, payload)
    with pytest.raises(ValueError):
        _evaluate(request)


@pytest.mark.parametrize("file", ["daily.csv", "model.bin", "predictions.json"])
def test_recovery_rereads_original_bytes(tmp_path, file):
    request, _, _ = _case(tmp_path)
    result = _evaluate(request)
    path = tmp_path / file
    original = path.read_bytes()
    path.write_bytes(original.replace(original[:1], b"X", 1))
    with pytest.raises(ValueError):
        ml.validate_ml_prediction_evaluation_receipt(result)


@pytest.mark.parametrize("field", ["metric_results", "row_sha256", "receipt_sha256", "source_refs"])
def test_recovery_rederives_receipt_instead_of_trusting_fields(tmp_path, field):
    request, _, _ = _case(tmp_path)
    result = _evaluate(request)
    changes = {
        "metric_results": {"mae": 0, "rmse": 0},
        "row_sha256": ("a" * 64,),
        "receipt_sha256": "b" * 64,
        "source_refs": ("fake",),
    }
    with pytest.raises(ValueError, match="drift"):
        ml.validate_ml_prediction_evaluation_receipt(
            result.model_copy(update={field: changes[field]})
        )


@pytest.mark.parametrize(
    "field", ["max_prediction_bytes", "max_model_bytes", "max_dataset_bytes", "max_rows"]
)
def test_budget_rejection_before_consumption(tmp_path, field):
    request, _, _ = _case(tmp_path)
    request[field] = 1
    with pytest.raises(ValueError, match="budget"):
        _evaluate(request)


@pytest.mark.parametrize(
    "field,value",
    [
        ("metric_names", ["r2"]),
        ("metric_names", ["mae", "mae"]),
        ("split_name", "train"),
        ("source_refs", [" "]),
        ("max_rows", True),
        ("unknown", "field"),
    ],
)
def test_request_boundaries(tmp_path, field, value):
    request, _, _ = _case(tmp_path)
    request[field] = value
    with pytest.raises(ValueError):
        _evaluate(request)


def test_validation_evaluation_enters_preview_with_traceable_metrics(tmp_path):
    request, _, daily = _case(tmp_path)
    receipt = _evaluate(request)
    training = HELPERS["training_payload"](HELPERS["prepare_daily"](daily))
    training["resource_profile"]["max_validation_rows"] = 4
    training["metrics"] = ["mae", "rmse"]
    training["metric_results"] = dict(receipt.metric_results)
    training["metric_directions"] = {"mae": "lower_is_better", "rmse": "lower_is_better"}
    training["benchmark_metric_targets"] = {}
    training["prediction_evaluation"] = receipt.model_dump(mode="json")
    preview = HELPERS["compile_daily"](training)
    assert preview.prediction_evaluation == receipt
    assert {e.source_ref for e in preview.metric_evidence} == {receipt.receipt_sha256}
    assert preview.training_run_permitted is False
    training["metric_results"]["mae"] = 0
    with pytest.raises(ValueError, match="evaluation"):
        HELPERS["compile_daily"](training)


@pytest.mark.parametrize("bad", ["not-a-number", "nan", "inf", "-inf"])
def test_invalid_frozen_target_rejected(tmp_path, bad):
    request, _, _ = _case(tmp_path, targets=(bad,))
    with pytest.raises(ValueError, match="target"):
        _evaluate(request)


def test_residual_overflow_rejected_and_large_finite_errors_supported(tmp_path):
    request, payload, _ = _case(tmp_path, targets=(-1e308,))
    payload["predictions"][0]["prediction"] = 1e308
    _rewrite(request, payload)
    with pytest.raises(ValueError, match="overflow"):
        _evaluate(request)
    payload["predictions"][0]["prediction"] = 0
    _rewrite(request, payload)
    assert _evaluate(request).metric_results == {"mae": 1e308, "rmse": 1e308}


@pytest.mark.parametrize(
    "artifact,field,value",
    [
        ("model_artifact", "role", "raw_output"),
        ("model_artifact", "producing_run_id", "wrong"),
        ("prediction_artifact", "role", "model"),
        ("prediction_artifact", "producing_run_id", "wrong"),
        ("prediction_artifact", "media_type", "text/plain"),
        ("prediction_artifact", "sha256", "a" * 64),
        ("prediction_artifact", "byte_size", 1),
        ("model_artifact", "sha256", "b" * 64),
    ],
)
def test_artifact_receipt_context_and_bytes_checked(tmp_path, artifact, field, value):
    request, _, _ = _case(tmp_path)
    request[artifact][field] = value
    with pytest.raises(ValueError):
        _evaluate(request)


@pytest.mark.parametrize("kind", ["missing", "remote", "relative", "symlink"])
def test_explicit_local_artifact_path_required(tmp_path, kind):
    request, _, _ = _case(tmp_path)
    if kind == "missing":
        request["model_artifact"]["uri"] = str(tmp_path / "missing.bin")
    elif kind == "remote":
        request["model_artifact"]["uri"] = "https://example.invalid/model.bin"
    elif kind == "relative":
        request["model_artifact"]["uri"] = "model.bin"
    else:
        link = tmp_path / "link.bin"
        link.symlink_to(tmp_path / "model.bin")
        request["model_artifact"]["uri"] = str(link)
    with pytest.raises(ValueError):
        _evaluate(request)


def test_prediction_read_race_after_core_verification_rejected(tmp_path, monkeypatch):
    import chem_compute_ml.prediction_evaluation as evaluator

    request, _, _ = _case(tmp_path)
    original = evaluator.verify_artifact_file

    def verify_then_change(artifact):
        result = original(artifact)
        if artifact.artifact_id == "predictions.fixture":
            result.write_bytes(result.read_bytes().replace(b"3.5", b"9.5"))
        return result

    monkeypatch.setattr(evaluator, "verify_artifact_file", verify_then_change)
    with pytest.raises(ValueError, match="changed"):
        _evaluate(request)


def test_ambiguous_json_keys_rejected(tmp_path):
    request, payload, _ = _case(tmp_path)
    path = tmp_path / "predictions.json"
    raw = json.dumps(payload).replace('"prediction": 3.5', '"prediction": 0, "prediction": 3.5')
    path.write_text(raw)
    request["prediction_artifact"] = _artifact(
        path, "predictions.fixture", "raw_output", "run.evaluate.fixture"
    )
    with pytest.raises(ValueError, match="duplicate JSON"):
        _evaluate(request)


def test_new_source_process_recovery(tmp_path):
    request, _, _ = _case(tmp_path)
    receipt = _evaluate(request)
    saved = tmp_path / "evaluation.json"
    saved.write_text(receipt.model_dump_json())
    script = tmp_path / "replay.py"
    source = (
        "import sys\nfrom pathlib import Path\nimport chem_compute_ml as ml\n"
        "r = ml.MlPredictionEvaluationReceipt.model_validate_json(Path(sys.argv[1]).read_text())\n"
        "print(ml.validate_ml_prediction_evaluation_receipt(r).receipt_sha256)\n"
    )
    compile(source, str(script), "exec")
    script.write_text(source)
    result = subprocess.run(
        [sys.executable, str(script), str(saved)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == receipt.receipt_sha256


@pytest.mark.parametrize("change", ["test", "model", "training_profile", "dataset", "receipt"])
def test_imported_evaluation_cannot_be_rebound_in_preview(tmp_path, change):
    request, _, daily = _case(tmp_path, split="test" if change == "test" else "validation")
    receipt = _evaluate(request)
    training = HELPERS["training_payload"](HELPERS["prepare_daily"](daily))
    training["resource_profile"]["max_validation_rows"] = 4
    training.update(
        metrics=["mae", "rmse"],
        metric_results=receipt.metric_results,
        metric_directions={},
        benchmark_metric_targets={},
        prediction_evaluation=receipt.model_dump(mode="json"),
    )
    if change == "model":
        training["model_output_contract"]["model_artifact_ref"] = "other-model"
    elif change == "training_profile":
        training["training_profile_ref"] = "other-profile"
    elif change == "dataset":
        other = tmp_path / "other"
        other.mkdir()
        _, _, different = _case(other)
        training["input_preview"] = HELPERS["prepare_daily"](different).model_dump(mode="json")
    elif change == "receipt":
        training["prediction_evaluation"]["receipt_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="evaluation"):
        HELPERS["compile_daily"](training)


def test_evaluation_binding_survives_existing_ranking_archive_restart(tmp_path):
    from datetime import UTC, datetime

    from chem_compute_ops import SqliteDurableStateStore

    request, _, daily = _case(tmp_path)
    receipt = _evaluate(request)
    training = HELPERS["training_payload"](HELPERS["prepare_daily"](daily))
    training["resource_profile"]["max_validation_rows"] = 4
    training.update(
        metrics=["mae", "rmse"],
        metric_results=receipt.metric_results,
        metric_directions={},
        benchmark_metric_targets={},
        prediction_evaluation=receipt.model_dump(mode="json"),
    )
    preview = HELPERS["compile_daily"](training)
    ranking = ml.MlActiveLearningBridgeRequest(
        request_id="ranking.evaluated",
        training_preview=preview,
        candidate_pool_ref="pool.fixture",
        benchmark_payload=json.loads(
            (Path(__file__).parent / "fixtures/ml_screening_metrics.json").read_text()
        ),
        acquisition_function="expected_improvement",
        selection_criteria=(
            ml.MlActiveLearningSelectionCriterion(
                criterion_id="criterion.fixture",
                acquisition_function="expected_improvement",
                score_field="score",
                uncertainty_field="uncertainty",
                direction="descending",
                evidence_refs=(receipt.receipt_sha256,),
                rationale="synthetic evaluation binding",
            ),
        ),
        top_k=2,
        source_refs=["predictions.synthetic"],
    )
    database = tmp_path / "ranking.sqlite"
    result = ml.persist_ml_active_learning_bridge(
        ranking,
        state_store=SqliteDurableStateStore(database_path=database),
        recorded_at=datetime.now(UTC),
    )
    assert (
        ml.read_ml_active_learning_bridge(
            "ranking.evaluated", state_store=SqliteDurableStateStore(database_path=database)
        )
        == result
    )
    archived = ml.build_ml_ranking_snapshot(ranking)
    assert archived.request.training_preview.prediction_evaluation == receipt
    (tmp_path / "model.bin").write_bytes(b"changed")
    with pytest.raises(ValueError):
        ml.read_ml_active_learning_bridge(
            "ranking.evaluated", state_store=SqliteDurableStateStore(database_path=database)
        )
