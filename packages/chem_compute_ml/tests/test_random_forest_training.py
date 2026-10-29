"""Synthetic frozen data and recording estimators only; no real fit or inference."""

from __future__ import annotations

import importlib
import json
import runpy
import sys
from pathlib import Path
from types import ModuleType

import pytest

import chem_compute_ml as ml

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_daily_training_preview.py")))


@pytest.fixture
def training_manifest(tmp_path):
    prep = HELPERS["training_payload"](
        HELPERS["prepare_daily"](HELPERS["daily_input_payload"](tmp_path))
    )
    prep.pop("metric_results")
    return ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(
            json.dumps(
                {
                    "training_preparation": prep,
                    "parameters": {
                        "n_estimators": 3,
                        "criterion": "squared_error",
                        "max_depth": 2,
                        "min_samples_split": 2,
                        "min_samples_leaf": 1,
                        "min_weight_fraction_leaf": 0.0,
                        "max_features": 1.0,
                        "max_leaf_nodes": None,
                        "min_impurity_decrease": 0.0,
                        "bootstrap": True,
                        "oob_score": False,
                        "n_jobs": 1,
                        "random_state": 17,
                        "verbose": 0,
                        "warm_start": False,
                        "ccp_alpha": 0.0,
                        "max_samples": None,
                        "monotonic_cst": None,
                    },
                    "value_encoding": "finite_float64",
                    "data_limits": {
                        "max_dataset_bytes": 1_000_000,
                        "max_rows": 4,
                        "max_cells": 8,
                    },
                }
            )
        )
    )


def test_adapter_consumes_only_fixed_training_and_validation(training_manifest, monkeypatch):
    adapter = importlib.import_module("chem_compute_ml.random_forest_training")
    calls = []

    class RecordingForest:
        def __init__(self, **kwargs):
            calls.append(("init", kwargs))

        def fit(self, x, y, *, sample_weight):
            assert sample_weight is None
            calls.append(("fit", x, y))
            return self

        def predict(self, x):
            calls.append(("predict", x))
            return [3.75]

    monkeypatch.setattr(adapter, "_load_random_forest", lambda version: RecordingForest)
    request = adapter.MlRandomForestTrainingRequest(
        contract_version="chem_compute_ml.random_forest_training.v1",
        manifest=training_manifest,
        expected_sklearn_version="1.9.1",
    )
    result = adapter.fit_ml_random_forest(request)
    assert calls == [
        ("init", training_manifest.request.parameters),
        ("fit", ((1.0,), (2.0,)), (2.0, 3.0)),
        ("predict", ((3.0,),)),
    ]
    assert isinstance(result.estimator, RecordingForest)
    assert result.manifest == training_manifest
    assert result.data == ml.load_ml_training_manifest(training_manifest)
    assert result.validation_predictions == (3.75,)
    assert result.validation_rows == (
        {"row_sha256": result.data.validation.row_sha256[0], "prediction": 3.75},
    )
    assert result.sklearn_version == "1.9.1"
    restored = adapter.MlRandomForestTrainingRequest.model_validate_json(request.model_dump_json())
    assert restored == request
    assert adapter.fit_ml_random_forest(restored).validation_rows == result.validation_rows


@pytest.fixture
def recording_backend(monkeypatch):
    adapter = importlib.import_module("chem_compute_ml.random_forest_training")
    calls = []
    behavior = {"predictions": [3.75], "failure": None}

    class RecordingForest:
        def __init__(self, **kwargs):
            calls.append(("init", kwargs))
            if behavior["failure"] == "init":
                raise RuntimeError("synthetic init failure")

        def fit(self, x, y, *, sample_weight):
            calls.append(("fit", x, y, sample_weight))
            if behavior["failure"] == "fit":
                raise RuntimeError("synthetic fit failure")
            return self

        def predict(self, x):
            calls.append(("predict", x))
            if behavior["failure"] == "predict":
                raise RuntimeError("synthetic predict failure")
            return behavior["predictions"]

    def load(version):
        calls.append(("load", version))
        return RecordingForest

    monkeypatch.setattr(adapter, "_load_random_forest", load)
    return adapter, calls, behavior


def _request(adapter, manifest):
    return adapter.MlRandomForestTrainingRequest(
        contract_version="chem_compute_ml.random_forest_training.v1",
        manifest=manifest,
        expected_sklearn_version="1.9.1",
    )


def _recompile(manifest, **updates):
    request = manifest.request.model_copy(update=updates)
    return ml.compile_ml_training_manifest(request)


@pytest.mark.parametrize(
    "change",
    [
        {"n_estimators": 0},
        {"n_estimators": True},
        {"criterion": "poisson"},
        {"max_depth": 0},
        {"min_samples_split": 1},
        {"min_samples_split": 0.5},
        {"min_samples_leaf": 0},
        {"min_samples_leaf": False},
        {"min_weight_fraction_leaf": 0.6},
        {"max_features": 0},
        {"max_features": 1.1},
        {"max_features": 2},
        {"max_features": True},
        {"max_features": "automatic"},
        {"max_leaf_nodes": 1},
        {"min_impurity_decrease": -1},
        {"bootstrap": "yes"},
        {"oob_score": True},
        {"oob_score": 0},
        {"n_jobs": -1},
        {"n_jobs": 0},
        {"n_jobs": 2},
        {"n_jobs": True},
        {"random_state": 18},
        {"random_state": -1},
        {"random_state": 2**32},
        {"verbose": False},
        {"verbose": 1},
        {"warm_start": True},
        {"warm_start": 0},
        {"ccp_alpha": -1},
        {"max_samples": 3},
        {"max_samples": 1.1},
        {"max_samples": True},
        {"bootstrap": False, "max_samples": 1},
        {"monotonic_cst": [1]},
        {"unexpected": "value"},
    ],
)
def test_bad_parameters_rejected_before_backend_load(training_manifest, recording_backend, change):
    adapter, calls, _ = recording_backend
    manifest = _recompile(
        training_manifest, parameters={**training_manifest.request.parameters, **change}
    )
    with pytest.raises(ValueError):
        adapter.fit_ml_random_forest(_request(adapter, manifest))
    assert calls == []


@pytest.mark.parametrize(
    "parameter",
    [
        "n_estimators",
        "criterion",
        "max_depth",
        "min_samples_split",
        "min_samples_leaf",
        "min_weight_fraction_leaf",
        "max_features",
        "max_leaf_nodes",
        "min_impurity_decrease",
        "bootstrap",
        "oob_score",
        "n_jobs",
        "random_state",
        "verbose",
        "warm_start",
        "ccp_alpha",
        "max_samples",
        "monotonic_cst",
    ],
)
def test_no_constructor_parameter_has_a_hidden_default(
    training_manifest, recording_backend, parameter
):
    adapter, calls, _ = recording_backend
    parameters = dict(training_manifest.request.parameters)
    del parameters[parameter]
    manifest = _recompile(training_manifest, parameters=parameters)
    with pytest.raises(ValueError):
        adapter.fit_ml_random_forest(_request(adapter, manifest))
    assert calls == []


@pytest.mark.parametrize(
    "change",
    [
        {"max_features": 1, "max_samples": 2},
        {"max_features": "sqrt", "max_samples": 0.5},
        {"max_features": "log2", "bootstrap": False},
        {"criterion": "absolute_error", "max_depth": None},
        {"criterion": "friedman_mse", "max_leaf_nodes": 2},
    ],
)
def test_supported_parameter_variants_pass_exactly_to_new_estimator(
    training_manifest, recording_backend, change
):
    adapter, calls, _ = recording_backend
    parameters = {**training_manifest.request.parameters, **change}
    manifest = _recompile(training_manifest, parameters=parameters)
    result = adapter.fit_ml_random_forest(_request(adapter, manifest))
    assert calls[1] == ("init", parameters)
    assert result.manifest.request.parameters == parameters


@pytest.mark.parametrize(
    "mutation", ["source", "missing_source", "hash", "copied_seed", "family", "stop"]
)
def test_invalid_source_or_copied_context_rejected_before_backend(
    tmp_path, training_manifest, recording_backend, mutation
):
    adapter, calls, _ = recording_backend
    manifest = training_manifest
    if mutation == "source":
        (tmp_path / "daily.csv").write_text("changed")
    elif mutation == "missing_source":
        (tmp_path / "daily.csv").unlink()
    elif mutation == "hash":
        manifest = manifest.model_copy(update={"training_data_sha256": "0" * 64})
    else:
        prep = manifest.request.training_preparation
        if mutation == "copied_seed":
            prep = prep.model_copy(
                update={
                    "resource_profile": prep.resource_profile.model_copy(update={"random_seed": 18})
                }
            )
            manifest = manifest.model_copy(
                update={
                    "request": manifest.request.model_copy(update={"training_preparation": prep})
                }
            )
        elif mutation == "family":
            manifest = _recompile(
                manifest, training_preparation=prep.model_copy(update={"model_family": "other"})
            )
        else:
            stop = prep.stop_conditions[0].model_copy(
                update={"kind": "max_epochs", "max_epochs": 2}
            )
            manifest = _recompile(
                manifest, training_preparation=prep.model_copy(update={"stop_conditions": (stop,)})
            )
    with pytest.raises((ValueError, OSError)):
        adapter.fit_ml_random_forest(_request(adapter, manifest))
    assert calls == []


@pytest.mark.parametrize("field", ["ccp_alpha", "max_features", "min_weight_fraction_leaf"])
@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_copied_parameter_is_not_json_normalized(
    training_manifest, recording_backend, field, invalid
):
    adapter, calls, _ = recording_backend
    manifest = training_manifest.model_copy(
        update={
            "request": training_manifest.request.model_copy(
                update={"parameters": {**training_manifest.request.parameters, field: invalid}}
            )
        }
    )
    request = _request(adapter, training_manifest).model_copy(update={"manifest": manifest})
    with pytest.raises(ValueError):
        adapter.fit_ml_random_forest(request)
    assert calls == []


@pytest.mark.parametrize(
    "predictions", [[], [1, 2], [[1]], [True], ["1"], [None], [float("nan")], [float("inf")]]
)
def test_bad_backend_predictions_have_no_successful_result(
    training_manifest, recording_backend, predictions
):
    adapter, calls, behavior = recording_backend
    behavior["predictions"] = predictions
    with pytest.raises(ValueError):
        adapter.fit_ml_random_forest(_request(adapter, training_manifest))
    assert [call[0] for call in calls] == ["load", "init", "fit", "predict"]


@pytest.mark.parametrize("stage", ["init", "fit", "predict"])
def test_backend_failure_is_not_automatically_retried(training_manifest, recording_backend, stage):
    adapter, calls, behavior = recording_backend
    behavior["failure"] = stage
    request = _request(adapter, training_manifest)
    with pytest.raises(RuntimeError, match="synthetic"):
        adapter.fit_ml_random_forest(request)
    assert [call[0] for call in calls].count(stage) == 1
    assert calls[-1][0] == stage
    # A subsequent explicit invocation starts a fresh estimator; this is not
    # checkpoint recovery and does not automatically retry an external job.
    behavior["failure"] = None
    calls.clear()
    assert adapter.fit_ml_random_forest(request).validation_predictions == (3.75,)
    assert [call[0] for call in calls] == ["load", "init", "fit", "predict"]


@pytest.mark.parametrize("version", ["1.8.0", "", "1.9", "1.10.0"])
def test_request_rejects_unsupported_version_before_loader(
    training_manifest, recording_backend, version
):
    adapter, calls, _ = recording_backend
    request = _request(adapter, training_manifest).model_copy(
        update={"expected_sklearn_version": version}
    )
    with pytest.raises(ValueError):
        adapter.fit_ml_random_forest(request)
    assert calls == []


def test_loader_checks_version_and_constructor_without_instantiating(monkeypatch):
    adapter = importlib.import_module("chem_compute_ml.random_forest_training")
    calls = []
    monkeypatch.setattr(adapter, "version", lambda name: "1.9.1")
    ensemble = ModuleType("sklearn.ensemble")

    class NeverConstruct:
        def __init__(self):
            calls.append("constructed")
            raise AssertionError("no real estimator")

    ensemble.RandomForestRegressor = NeverConstruct
    monkeypatch.setitem(sys.modules, "sklearn.ensemble", ensemble)
    with pytest.raises(ValueError, match="version mismatch"):
        adapter._load_random_forest("1.9.0")
    with pytest.raises(ValueError, match="constructor changed"):
        adapter._load_random_forest("1.9.1")
    assert calls == []


def test_backend_mapping_is_not_a_prediction_vector(training_manifest, recording_backend):
    adapter, _, behavior = recording_backend
    behavior["predictions"] = {3.75: "not a prediction"}
    with pytest.raises(ValueError, match="one-dimensional"):
        adapter.fit_ml_random_forest(_request(adapter, training_manifest))


def test_recipe_order_and_interleaved_partitions_reach_backend(
    tmp_path, training_manifest, recording_backend
):
    adapter, calls, _ = recording_backend
    source = tmp_path / "daily.csv"
    source.write_text(
        "structure_group,reaction_group,b,a,target,split\n"
        "s1,r1,10,1,2,train\ns3,r3,30,3,4,validation\n"
        "s2,r2,20,2,3,train\ns4,r4,40,4,5,test\n"
    )
    raw = training_manifest.request.model_dump(mode="json")
    prep = raw["training_preparation"]
    prep["input_preview"]["dataset_snapshot"]["feature_recipe"]["feature_columns"] = ["a", "b"]
    prep["input_preview"]["feature_spec"]["columns"] = ["a", "b"]
    prep["model_output_contract"]["feature_columns"] = ["a", "b"]
    raw["data_limits"]["max_cells"] = 12
    helpers = runpy.run_path(str(Path(__file__).with_name("test_training_manifest.py")))
    helpers["_refreeze_payload"](raw, source)
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(raw))
    )
    result = adapter.fit_ml_random_forest(_request(adapter, manifest))
    assert calls[2] == ("fit", ((1.0, 10.0), (2.0, 20.0)), (2.0, 3.0), None)
    assert calls[3] == ("predict", ((3.0, 30.0),))
    assert result.data.train.source_row_indices == (0, 2)
    assert result.data.validation.source_row_indices == (1,)
    assert result.data.excluded_splits == (("test", 1),)
    assert result.data.train.group_values == (("s1", "r1"), ("s2", "r2"))
    assert list(tmp_path.iterdir()) == [source]


def test_electrochemical_labels_and_member_groups_reach_training_adapter(
    tmp_path, training_manifest, recording_backend
):
    adapter, calls, _ = recording_backend
    helpers = runpy.run_path(str(Path(__file__).with_name("test_electrochemical_group_members.py")))
    rows = [
        helpers["_row_members"](f"edge.{i}", (f"structure.{i}.a", f"structure.{i}.b"), split)
        for i, split in enumerate(["train", "validation", "test"])
    ]
    snapshot = ml.freeze_dataset_snapshot(helpers["_grouped_request"](tmp_path, rows))
    preview = ml.prepare_ml_input_object_preview(
        ml.MlInputObjectPreviewRequest.model_validate_json(
            json.dumps(helpers["_input_request"](snapshot))
        )
    )
    prep = HELPERS["training_payload"](preview)
    prep.pop("metric_results")
    prep["model_output_contract"]["target_column"] = "reaction_free_energy_ev"
    prep["model_output_contract"]["feature_columns"] = ["potential_v", "ph"]
    raw = training_manifest.request.model_dump(mode="json")
    raw["training_preparation"] = prep
    raw["data_limits"]["max_cells"] = 12
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(raw))
    )
    result = adapter.fit_ml_random_forest(_request(adapter, manifest))
    assert calls[2] == ("fit", ((0.0, 0.0),), (2.0,), None)
    assert result.data.group_columns == ("reaction_edge_ref", "structure_identity_refs")
    assert (
        len(
            result.manifest.request.training_preparation.input_preview.dataset_snapshot.label_provenance
        )
        == 3
    )
    assert result.validation_rows[0]["row_sha256"] == result.data.validation.row_sha256[0]


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_modes_use_same_adapter_without_controlled_admission(
    training_manifest, recording_backend, mode
):
    adapter, _, _ = recording_backend
    raw = training_manifest.request.model_dump(mode="json")
    raw["training_preparation"]["input_preview"]["execution_mode"] = mode
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(raw))
    )
    request = _request(adapter, manifest)
    restored = adapter.MlRandomForestTrainingRequest.model_validate_json(request.model_dump_json())
    result = adapter.fit_ml_random_forest(restored)
    assert result.manifest.request.training_preparation.input_preview.execution_mode == mode
    assert result.validation_predictions == (3.75,)


@pytest.mark.parametrize("feature", ["1e39", "-1e39"])
def test_finite_float64_feature_overflow_is_rejected_before_float32_backend(
    tmp_path, training_manifest, recording_backend, feature
):
    adapter, calls, _ = recording_backend
    path = tmp_path / "daily.csv"
    path.write_text(path.read_text().replace("s1,r1,1,2", f"s1,r1,{feature},2"))
    raw = training_manifest.request.model_dump(mode="json")
    helpers = runpy.run_path(str(Path(__file__).with_name("test_training_manifest.py")))
    helpers["_refreeze_payload"](raw, path)
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(raw))
    )
    with pytest.raises(ValueError, match="float32"):
        adapter.fit_ml_random_forest(_request(adapter, manifest))
    assert calls == []


def test_loader_allows_matching_signature_and_preserves_missing_dependency(monkeypatch):
    import inspect
    from importlib.metadata import PackageNotFoundError

    adapter = importlib.import_module("chem_compute_ml.random_forest_training")
    ensemble = ModuleType("sklearn.ensemble")

    class NeverConstruct:
        def __init__(self):
            raise AssertionError("loader must not construct an estimator")

    NeverConstruct.__signature__ = inspect.Signature(
        [
            inspect.Parameter(name, kind=inspect.Parameter.KEYWORD_ONLY)
            for name in adapter.MlRandomForestParameters.model_fields
        ]
    )
    ensemble.RandomForestRegressor = NeverConstruct
    monkeypatch.setitem(sys.modules, "sklearn.ensemble", ensemble)
    monkeypatch.setattr(adapter, "version", lambda name: "1.9.1")
    assert adapter._load_random_forest("1.9.1") is NeverConstruct

    def missing(name):
        raise PackageNotFoundError(name)

    monkeypatch.setattr(adapter, "version", missing)
    with pytest.raises(PackageNotFoundError):
        adapter._load_random_forest("1.9.1")


def test_public_api_import_does_not_load_optional_backend():
    import os
    import subprocess

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, chem_compute_ml as ml; assert 'sklearn' not in sys.modules; assert callable(ml.fit_ml_random_forest)",
        ],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_recorded_predictions_feed_existing_row_evaluator_and_replay(
    tmp_path, training_manifest, recording_backend
):
    adapter, _, _ = recording_backend
    helpers = runpy.run_path(str(Path(__file__).with_name("test_prediction_evaluation.py")))
    evaluation, payload, daily = helpers["_case"](tmp_path, targets=(4,))
    # Opaque fixture model bytes are never a serialization of our fake forest
    # and do not claim that a stored model generated these predictions.
    preparation = HELPERS["training_payload"](HELPERS["prepare_daily"](daily))
    preparation.pop("metric_results")
    raw = training_manifest.request.model_dump(mode="json")
    raw["training_preparation"] = preparation
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(raw))
    )
    result = adapter.fit_ml_random_forest(_request(adapter, manifest))
    payload["predictions"] = list(result.validation_rows)
    helpers["_rewrite"](evaluation, payload)
    receipt = helpers["_evaluate"](evaluation)
    assert receipt.metric_results == {"mae": 0.25, "rmse": 0.25}
    assert receipt.model_execution_verified is False
    restored = ml.MlPredictionEvaluationReceipt.model_validate_json(receipt.model_dump_json())
    assert ml.validate_ml_prediction_evaluation_receipt(restored) == receipt
