"""Transferred synthetic intervals and opaque bytes; no model is executed."""

import copy
import csv
import io
import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from chem_compute_core.contracts import GateStatus, MethodProfile
from chem_compute_ml.external_evaluation import (
    ExternalEvaluationMetricRecord,
    build_calibration_gate,
)

import chem_compute_ml as ml

FIXTURE = runpy.run_path(str(Path(__file__).with_name("test_prediction_evaluation.py")))


def _case(tmp_path, *, split="validation"):
    request, payload, daily = FIXTURE["_case"](tmp_path, split=split)
    spec = {
        "nominal_coverage": 0.75,
        "max_absolute_coverage_error": 0.0,
        "method_profile_ref": "method.synthetic-interval.v1",
        "uncertainty_profile_ref": "uncertainty.synthetic-interval.v1",
        "target_unit": "eV",
        "source_refs": ["source.synthetic-interval"],
    }
    request["interval_spec"] = spec
    payload["contract_version"] = "chem_compute_ml.row_predictions.v2"
    payload["interval_spec"] = spec.copy()
    for index, row in enumerate(payload["predictions"]):
        truth = row["prediction"] - 0.5
        row["lower_bound"] = truth if index < 3 else truth + 0.25
        row["upper_bound"] = truth + 0.25 if index < 3 else truth + 1
    FIXTURE["_rewrite"](request, payload)
    return request, payload, daily


def _evaluate(request):
    return ml.evaluate_ml_prediction_artifact(
        ml.MlPredictionEvaluationRequest.model_validate_json(json.dumps(request))
    )


def test_intervals_recomputed_against_frozen_holdout_labels(tmp_path):
    request, _, _ = _case(tmp_path)
    receipt = _evaluate(request)
    assert receipt.interval_coverage.sample_count == 4
    assert receipt.interval_coverage.covered_count == 3
    assert receipt.interval_coverage.empirical_coverage == 0.75
    assert receipt.interval_coverage.within_declared_tolerance is True
    assert receipt.interval_coverage.uncertainty_calibrated is False
    assert receipt.interval_coverage.mean_interval_width == 0.375
    assert receipt.interval_coverage.max_interval_width == 0.75
    assert receipt.interval_coverage.target_unit == "eV"
    assert receipt.contract_version == "chem_compute_ml.prediction_evaluation.v2"
    assert receipt.metric_results == {"mae": 0.5, "rmse": 0.5}


@pytest.mark.parametrize("split", ["validation", "test"])
def test_json_recovery_rereads_without_writes(tmp_path, split):
    request, _, _ = _case(tmp_path, split=split)
    before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in tmp_path.iterdir()}
    receipt = _evaluate(request)
    restored = ml.MlPredictionEvaluationReceipt.model_validate_json(receipt.model_dump_json())
    assert ml.validate_ml_prediction_evaluation_receipt(restored) == receipt
    assert before == {
        path: (path.read_bytes(), path.stat().st_mtime_ns) for path in tmp_path.iterdir()
    }


def test_closed_boundaries_zero_width_and_point_outside_interval(tmp_path):
    request, payload, _ = _case(tmp_path)
    # The first row is exactly on both bounds; the second exactly on the upper.
    for index, row in enumerate(payload["predictions"]):
        target = row["prediction"] - 0.5
        row["lower_bound"] = target - (1 if index == 1 else 0)
        row["upper_bound"] = target if index < 2 else target + 1
    FIXTURE["_rewrite"](request, payload)
    result = _evaluate(request).interval_coverage
    assert result.covered_count == 4
    assert result.empirical_coverage == 1
    assert result.within_declared_tolerance is False


@pytest.mark.parametrize(
    "changes",
    [
        {"nominal_coverage": 0},
        {"nominal_coverage": 1},
        {"nominal_coverage": True},
        {"nominal_coverage": "0.75"},
        {"nominal_coverage": float("nan")},
        {"max_absolute_coverage_error": -1},
        {"max_absolute_coverage_error": 2},
        {"max_absolute_coverage_error": True},
        {"max_absolute_coverage_error": float("inf")},
        {"target_unit": ""},
        {"target_unit": " eV"},
        {"method_profile_ref": " "},
        {"uncertainty_profile_ref": ""},
        {"source_refs": []},
        {"source_refs": ["a", "a"]},
        {"source_refs": [" a"]},
        {"unknown": 1},
    ],
)
def test_interval_spec_is_explicit_and_strict(tmp_path, changes):
    request, _, _ = _case(tmp_path)
    request["interval_spec"].update(changes)
    with pytest.raises(ValueError):
        _evaluate(request)


@pytest.mark.parametrize(
    "field",
    [
        "nominal_coverage",
        "max_absolute_coverage_error",
        "method_profile_ref",
        "uncertainty_profile_ref",
        "target_unit",
        "source_refs",
    ],
)
def test_file_interval_policy_must_exactly_match_request(tmp_path, field):
    request, payload, _ = _case(tmp_path)
    payload["interval_spec"][field] = "other" if field != "source_refs" else ["other"]
    FIXTURE["_rewrite"](request, payload)
    with pytest.raises(ValueError, match="context binding"):
        _evaluate(request)


@pytest.mark.parametrize("value", [False, "0.0"])
def test_file_policy_cannot_coerce_values_that_compare_equal(tmp_path, value):
    request, payload, _ = _case(tmp_path)
    payload["interval_spec"]["max_absolute_coverage_error"] = value
    FIXTURE["_rewrite"](request, payload)
    with pytest.raises(ValueError):
        _evaluate(request)


@pytest.mark.parametrize(
    "change", ["v1_with_spec", "v2_without_spec", "missing_spec", "unexpected_row_field"]
)
def test_file_version_and_interval_shape_are_unambiguous(tmp_path, change):
    request, payload, _ = _case(tmp_path)
    if change == "v1_with_spec":
        payload["contract_version"] = "chem_compute_ml.row_predictions.v1"
    elif change == "v2_without_spec":
        request.pop("interval_spec")
    elif change == "missing_spec":
        payload.pop("interval_spec")
    else:
        payload["predictions"][0]["ground_truth"] = 0
    FIXTURE["_rewrite"](request, payload)
    with pytest.raises(ValueError):
        _evaluate(request)


@pytest.mark.parametrize("field", ["lower_bound", "upper_bound"])
@pytest.mark.parametrize("value", [None, True, "1", float("nan"), float("inf"), -float("inf")])
def test_bounds_must_be_finite_native_numbers(tmp_path, field, value):
    request, payload, _ = _case(tmp_path)
    payload["predictions"][0][field] = value
    FIXTURE["_rewrite"](request, payload)
    with pytest.raises(ValueError):
        _evaluate(request)


@pytest.mark.parametrize("change", ["reversed", "missing", "overflow"])
def test_invalid_interval_bounds_are_rejected(tmp_path, change):
    request, payload, _ = _case(tmp_path)
    row = payload["predictions"][0]
    if change == "reversed":
        row.update(lower_bound=5, upper_bound=4)
    elif change == "missing":
        row.pop("upper_bound")
    else:
        row.update(lower_bound=-1e308, upper_bound=1e308)
    FIXTURE["_rewrite"](request, payload)
    with pytest.raises(ValueError):
        _evaluate(request)


@pytest.mark.parametrize("change", ["missing", "duplicate", "extra", "train", "test"])
def test_intervals_must_cover_exact_complete_holdout(tmp_path, change):
    request, payload, _ = _case(tmp_path)
    if change == "missing":
        payload["predictions"].pop()
    elif change == "duplicate":
        payload["predictions"][0] = payload["predictions"][1]
    elif change == "extra":
        payload["predictions"].append({**payload["predictions"][0], "row_sha256": "f" * 64})
    else:
        rows = list(csv.DictReader(io.StringIO((tmp_path / "daily.csv").read_text())))
        payload["predictions"][0]["row_sha256"] = FIXTURE["_sha"](
            next(row for row in rows if row["split"] == change)
        )
    FIXTURE["_rewrite"](request, payload)
    with pytest.raises(ValueError):
        _evaluate(request)


@pytest.mark.parametrize(
    "budget", ["max_prediction_bytes", "max_model_bytes", "max_dataset_bytes", "max_rows"]
)
def test_interval_evaluation_keeps_all_existing_budgets(tmp_path, budget):
    request, _, _ = _case(tmp_path)
    request[budget] = 1
    with pytest.raises(ValueError, match="budget"):
        _evaluate(request)


@pytest.mark.parametrize("source", ["daily.csv", "predictions.json", "model.bin"])
def test_source_drift_blocks_receipt_recovery_and_calibration_export(tmp_path, source):
    request, _, _ = _case(tmp_path)
    receipt = _evaluate(request)
    with (tmp_path / source).open("ab") as handle:
        handle.write(b"changed")
    for validate in (
        ml.validate_ml_prediction_evaluation_receipt,
        ml.build_ml_interval_calibration_evidence,
    ):
        with pytest.raises(ValueError):
            validate(receipt)


@pytest.mark.parametrize(
    "field,value",
    [
        ("covered_count", 4),
        ("sample_count", 5),
        ("empirical_coverage", 1),
        ("absolute_coverage_error", 0.2),
        ("mean_interval_width", 0),
        ("max_interval_width", 0),
        ("target_unit", "hartree"),
        ("within_declared_tolerance", False),
        ("uncertainty_calibrated", True),
    ],
)
def test_self_rehashed_summary_cannot_replace_row_evidence(tmp_path, field, value):
    request, _, _ = _case(tmp_path)
    raw = _evaluate(request).model_dump(mode="json")
    raw["interval_coverage"][field] = value
    raw["receipt_sha256"] = FIXTURE["_sha"](
        {key: value for key, value in raw.items() if key != "receipt_sha256"}
    )
    with pytest.raises(ValueError):
        ml.validate_ml_prediction_evaluation_receipt(
            ml.MlPredictionEvaluationReceipt.model_validate_json(json.dumps(raw))
        )


def test_native_copied_boolean_summary_and_spec_rejected(tmp_path):
    request, _, _ = _case(tmp_path, split="test")
    receipt = _evaluate(request)
    bad = receipt.interval_coverage.model_copy(update={"covered_count": True})
    with pytest.raises(ValueError):
        ml.validate_ml_prediction_evaluation_receipt(
            receipt.model_copy(update={"interval_coverage": bad})
        )
    bad_spec = receipt.request.interval_spec.model_copy(
        update={"max_absolute_coverage_error": False}
    )
    bad_request = receipt.request.model_copy(update={"interval_spec": bad_spec})
    with pytest.raises(ValueError):
        ml.evaluate_ml_prediction_artifact(bad_request)


def test_v1_point_receipt_keeps_original_serialized_shape(tmp_path):
    request, _, _ = FIXTURE["_case"](tmp_path)
    receipt = _evaluate(request)
    assert receipt.contract_version == "chem_compute_ml.prediction_evaluation.v1"
    assert "interval_spec" not in receipt.request.model_dump(mode="json")
    assert "interval_coverage" not in receipt.model_dump(mode="json")
    old_shape = receipt.model_dump(mode="json")
    old_digest = old_shape.pop("receipt_sha256")
    assert old_digest == FIXTURE["_sha"](old_shape)
    assert (
        ml.validate_ml_prediction_evaluation_receipt(
            ml.MlPredictionEvaluationReceipt.model_validate_json(receipt.model_dump_json())
        )
        == receipt
    )
    with pytest.raises(ValueError, match="requires an interval"):
        ml.build_ml_interval_calibration_evidence(receipt)


def test_exported_counts_enter_existing_calibration_gate_without_certifying(tmp_path):
    request, _, _ = _case(tmp_path)
    receipt = _evaluate(request)
    evidence = ml.build_ml_interval_calibration_evidence(receipt)
    assert evidence.covered_count == 3
    assert evidence.sample_count == 4
    assert receipt.receipt_sha256 in evidence.source_refs
    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.mae",
        metric_name="mae",
        split_name="validation",
        observed_value=receipt.metric_results["mae"],
        prediction_kind="regression",
        evaluation_protocol_ref=request["evaluation_profile_ref"],
        source_refs=(receipt.receipt_sha256,),
        calibration_evidence=evidence,
    )
    assert build_calibration_gate([metric]).status == GateStatus.PASS
    assert receipt.interval_coverage.uncertainty_calibrated is False


def _training(request, daily):
    receipt = _evaluate(request)
    helpers = FIXTURE["HELPERS"]
    training = helpers["training_payload"](helpers["prepare_daily"](daily))
    training["resource_profile"]["max_validation_rows"] = 4
    training.update(
        metrics=["mae", "rmse"],
        metric_results=receipt.metric_results,
        metric_directions={},
        benchmark_metric_targets={},
        prediction_evaluation=receipt.model_dump(mode="json"),
    )
    return training


def test_interval_receipt_is_consumed_and_rechecked_in_existing_preview(tmp_path):
    request, _, daily = _case(tmp_path)
    training = _training(request, daily)
    preview = FIXTURE["HELPERS"]["compile_daily"](training)
    assert preview.prediction_evaluation.interval_coverage.covered_count == 3
    damaged = copy.deepcopy(training)
    damaged["prediction_evaluation"]["interval_coverage"]["covered_count"] = 4
    with pytest.raises(ValueError):
        FIXTURE["HELPERS"]["compile_daily"](damaged)


def test_interval_evidence_survives_sqlite_ranking_restart_and_refuses_drift(tmp_path):
    from datetime import UTC, datetime

    from chem_compute_ops import SqliteDurableStateStore

    request, _, daily = _case(tmp_path)
    receipt = _evaluate(request)
    preview = FIXTURE["HELPERS"]["compile_daily"](_training(request, daily))
    ranking = ml.MlActiveLearningBridgeRequest(
        request_id="ranking.interval",
        training_preview=preview,
        candidate_pool_ref="pool.synthetic",
        benchmark_payload=json.loads(
            (Path(__file__).parent / "fixtures/ml_screening_metrics.json").read_text()
        ),
        acquisition_function="expected_improvement",
        selection_criteria=(
            ml.MlActiveLearningSelectionCriterion(
                criterion_id="criterion.synthetic",
                acquisition_function="expected_improvement",
                score_field="score",
                uncertainty_field="uncertainty",
                direction="descending",
                evidence_refs=(receipt.receipt_sha256,),
                rationale="synthetic interval replay only",
            ),
        ),
        top_k=2,
        source_refs=(receipt.receipt_sha256,),
    )
    database = tmp_path / "ranking.sqlite"
    persisted = ml.persist_ml_active_learning_bridge(
        ranking,
        state_store=SqliteDurableStateStore(database_path=database),
        recorded_at=datetime.now(UTC),
    )
    assert (
        ml.read_ml_active_learning_bridge(
            ranking.request_id, state_store=SqliteDurableStateStore(database_path=database)
        )
        == persisted
    )
    snapshot = ml.build_ml_ranking_snapshot(ranking)
    assert snapshot.request.training_preview.prediction_evaluation == receipt
    assert (
        snapshot.request.training_preview.prediction_evaluation.interval_coverage.covered_count == 3
    )
    (tmp_path / "predictions.json").write_text("changed")
    with pytest.raises(ValueError):
        ml.read_ml_active_learning_bridge(
            ranking.request_id, state_store=SqliteDurableStateStore(database_path=database)
        )


def test_test_intervals_cannot_replace_validation_preview(tmp_path):
    request, _, daily = _case(tmp_path, split="test")
    training = _training(request, daily)
    with pytest.raises(ValueError, match="evaluation"):
        FIXTURE["HELPERS"]["compile_daily"](training)


def test_new_process_recovery_reads_current_sources(tmp_path):
    request, _, _ = _case(tmp_path)
    receipt = _evaluate(request)
    path = tmp_path / "receipt.json"
    path.write_text(receipt.model_dump_json())
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, chem_compute_ml as ml; r=ml.MlPredictionEvaluationReceipt.model_validate_json(open(sys.argv[1]).read()); print(ml.validate_ml_prediction_evaluation_receipt(r).receipt_sha256)",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == receipt.receipt_sha256


def test_interval_policy_is_versioned_and_declares_no_scientific_defaults(tmp_path):
    profile = MethodProfile.model_validate(
        yaml.safe_load(
            (
                Path(__file__).parents[3]
                / "docs/method_profiles/ml_holdout_interval_coverage_v1.yaml"
            ).read_text()
        )
    )
    request, _, _ = _case(tmp_path)
    receipt = _evaluate(request)
    assert f"{profile.profile_id}.v{profile.version}" in receipt.source_refs
    assert profile.parameters["file_contract"] == "chem_compute_ml.row_predictions.v2"
