"""Preparation shares budget and frozen-input checks with evaluation."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest

import chem_compute_ml as ml

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_daily_training_preview.py")))


@pytest.fixture
def preparation_payload(tmp_path):
    payload = HELPERS["training_payload"](
        HELPERS["prepare_daily"](HELPERS["daily_input_payload"](tmp_path))
    )
    payload.pop("metric_results")
    return payload


def test_prepare_before_observations_then_use_existing_evaluation(preparation_payload):
    request = ml.MlTrainingPreparationRequest.model_validate_json(json.dumps(preparation_payload))
    restored = ml.MlTrainingPreparationRequest.model_validate_json(request.model_dump_json())
    assert restored.model_dump(mode="json") == request.model_dump(mode="json")
    assert "metric_results" not in type(restored).model_fields
    evaluation = ml.MlTrainingEvaluationPreviewRequest.model_validate_json(
        json.dumps({**restored.model_dump(mode="json"), "metric_results": {"mae_ev": 0.2}})
    )
    assert ml.compile_ml_training_evaluation_preview(evaluation).dataset_ref == (
        restored.input_preview.dataset_ref
    )


@pytest.mark.parametrize(
    "failure",
    [
        "train_rows",
        "walltime",
        "remote",
        "side_effect",
        "duplicate_metric",
        "stop_metric",
        "unknown_target",
        "unknown_direction",
        "no_direction",
        "bad_direction",
        "output_target",
        "output_features",
        "registry",
        "claim",
        "split_groups",
        "unready",
        "source_bytes",
        "empty_train",
        "observed_metrics",
    ],
)
def test_preparation_rejects_invalid_inputs_and_budget(tmp_path, preparation_payload, failure):
    p = preparation_payload
    if failure == "train_rows":
        p["resource_profile"]["max_train_rows"] = 1
    elif failure == "walltime":
        p["stop_conditions"][0]["max_walltime_minutes"] = 6
    elif failure == "remote":
        p["resource_profile"]["remote_execution_permitted"] = True
    elif failure == "side_effect":
        p["resource_profile"]["side_effect_level"] = "P1"
    elif failure == "duplicate_metric":
        p["metrics"] *= 2
    elif failure == "stop_metric":
        p["stop_conditions"][0]["metric_name"] = "not.requested"
    elif failure == "unknown_target":
        p["benchmark_metric_targets"] = {"not.requested": 0.1}
    elif failure == "unknown_direction":
        p["metric_directions"]["not.requested"] = "lower_is_better"
    elif failure == "no_direction":
        p["metric_directions"] = {}
    elif failure == "bad_direction":
        p["metric_directions"]["mae_ev"] = "automatic"
    elif failure == "output_target":
        p["model_output_contract"]["target_column"] = "wrong"
    elif failure == "output_features":
        p["model_output_contract"]["feature_columns"] = ["wrong"]
    elif failure in {"registry", "claim"}:
        name = "registry_write_permitted" if failure == "registry" else "claim_release_permitted"
        p["model_output_contract"][name] = True
    elif failure == "split_groups":
        p["input_preview"]["split_spec"]["group_columns"] = []
    elif failure == "unready":
        p["input_preview"]["input_object_ready"] = False
    elif failure == "source_bytes":
        (tmp_path / "daily.csv").write_text("changed data")
    elif failure == "empty_train":
        p["input_preview"]["dataset_snapshot"]["split_refs"][0]["row_count"] = 0
    else:
        p["metric_results"] = {"mae_ev": 0.2}
    with pytest.raises(ValueError):
        ml.MlTrainingPreparationRequest.model_validate_json(json.dumps(p))


def test_copied_preparation_is_revalidated_at_json_boundary(preparation_payload):
    request = ml.MlTrainingPreparationRequest.model_validate_json(json.dumps(preparation_payload))
    changed = request.model_copy(
        update={
            "resource_profile": request.resource_profile.model_copy(update={"max_train_rows": 1})
        }
    )
    with pytest.raises(ValueError, match="resource budget"):
        ml.MlTrainingPreparationRequest.model_validate_json(changed.model_dump_json())
