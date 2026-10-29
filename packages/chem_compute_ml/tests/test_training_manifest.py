"""Fixed training inputs from frozen synthetic data, without fitting a model."""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import runpy
from dataclasses import FrozenInstanceError, asdict
from pathlib import Path

import pytest

import chem_compute_ml as ml

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_daily_training_preview.py")))


@pytest.fixture
def manifest_request(tmp_path):
    preparation = HELPERS["training_payload"](
        HELPERS["prepare_daily"](HELPERS["daily_input_payload"](tmp_path))
    )
    preparation.pop("metric_results")
    return {
        "training_preparation": preparation,
        "parameters": {"max_depth": 3, "random_state": 17},
        "value_encoding": "finite_float64",
        "data_limits": {"max_dataset_bytes": 1_000_000, "max_rows": 4, "max_cells": 8},
    }


def test_manifest_loads_fixed_train_validation_and_excludes_test(manifest_request):
    request = ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
    manifest = ml.compile_ml_training_manifest(request)
    data = ml.load_ml_training_manifest(manifest)
    assert data.feature_columns == ("feature",)
    assert data.target_column == "target"
    assert data.group_columns == ("structure_group", "reaction_group")
    assert data.train.features == ((1.0,), (2.0,))
    assert data.train.targets == (2.0, 3.0)
    assert data.train.source_row_indices == (0, 1)
    assert data.train.group_values == (("s1", "r1"), ("s2", "r2"))
    assert data.validation.features == ((3.0,),)
    assert data.validation.targets == (4.0,)
    assert data.excluded_splits == (("test", 1),)
    assert not hasattr(data, "test")
    restored = ml.MlPreparedTrainingManifest.model_validate_json(manifest.model_dump_json())
    assert ml.load_ml_training_manifest(restored) == data


def _refreeze_payload(payload, source):
    preview = payload["training_preparation"]["input_preview"]
    old = preview["dataset_snapshot"]
    freeze = ml.DatasetFreezeRequest.model_validate_json(
        json.dumps(
            {
                "dataset_id": old["dataset_id"],
                "source_path": str(source),
                "source_refs": old["source_refs"],
                "split_strategy": old["split_strategy"],
                "feature_recipe": old["feature_recipe"],
                "row_identity_columns": old["group_columns"],
                "electrochemical_policy": old["electrochemical_policy"],
            }
        )
    )
    snapshot = ml.freeze_dataset_snapshot(freeze)
    preview["dataset_snapshot"] = snapshot.model_dump(mode="json")
    preview["split_spec"] = snapshot.split_spec


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_actual_engine_checks_materializes_and_fake_consumer_reads_fixed_data(
    tmp_path, manifest_request, mode
):
    from chem_compute_core.contracts import CalculationTask, EngineFamily, GateStatus
    from chem_compute_ml.local_output import validate_training_manifest
    from chem_compute_ml.plugin import MlEngine

    manifest_request["training_preparation"]["input_preview"]["execution_mode"] = mode
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
    )
    path = tmp_path / "training.json"
    path.write_text(manifest.model_dump_json())
    task = CalculationTask(
        task_id="fixture.train",
        engine_family=EngineFamily.ML,
        method_profile_id="method.ml.fixture",
        input_refs=[str(path)],
    )
    engine = MlEngine()
    assert engine.validate_task(task).status == GateStatus.PASS
    workdir = tmp_path / "rendered"
    bundle = engine.render_inputs(task, workdir)
    assert bundle.artifact_refs == [str(workdir / path.name)]
    assert (workdir / path.name).read_bytes() == path.read_bytes()
    reloaded = ml.MlPreparedTrainingManifest.model_validate_json(
        json.dumps(validate_training_manifest(workdir / path.name))
    )
    # A recording consumer observes the exact data API; no estimator is created.
    consumed = []
    consumed.append(ml.load_ml_training_manifest(reloaded))
    assert consumed[0].train.targets == (2.0, 3.0)
    assert consumed[0].validation.targets == (4.0,)
    assert not hasattr(consumed[0], "test")
    with pytest.raises(FrozenInstanceError):
        consumed[0].train.targets = (99.0,)
    with pytest.raises(ValueError, match="new_absolute_directory"):
        engine.render_inputs(task, workdir)
    source = tmp_path / "daily.csv"
    source.write_text(source.read_text().replace("s1,r1,1,2", "s1,r1,1,9"))
    assert engine.validate_task(task).status == GateStatus.BLOCKED


@pytest.mark.parametrize("field", ["feature", "target"])
@pytest.mark.parametrize("invalid", ["NaN", "inf", "-Infinity", "", "one", "1e999"])
def test_freshly_frozen_non_numeric_or_nonfinite_values_are_not_training_inputs(
    tmp_path, manifest_request, field, invalid
):
    source = tmp_path / "daily.csv"
    rows = list(csv.DictReader(source.read_text().splitlines()))
    rows[0][field] = invalid
    with source.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    _refreeze_payload(manifest_request, source)
    with pytest.raises(ValueError, match="finite numeric"):
        ml.compile_ml_training_manifest(
            ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
        )


@pytest.mark.parametrize(
    "failure",
    ["byte", "rows", "cells", "bool_limit", "encoding", "group", "features", "budget", "source"],
)
def test_manifest_rejects_invalid_preparation_and_limits(tmp_path, manifest_request, failure):
    if failure in {"byte", "rows", "cells"}:
        key = {"byte": "max_dataset_bytes", "rows": "max_rows", "cells": "max_cells"}[failure]
        manifest_request["data_limits"][key] = 1
    elif failure == "bool_limit":
        manifest_request["data_limits"]["max_rows"] = True
    elif failure == "encoding":
        manifest_request["value_encoding"] = "automatic_preprocessing"
    elif failure == "group":
        manifest_request["training_preparation"]["input_preview"]["split_spec"][
            "group_columns"
        ] = []
    elif failure == "features":
        manifest_request["training_preparation"]["input_preview"]["feature_spec"]["columns"] = [
            "target"
        ]
    elif failure == "budget":
        manifest_request["training_preparation"]["resource_profile"]["max_train_rows"] = 1
    else:
        (tmp_path / "daily.csv").write_text("changed data")
    with pytest.raises(ValueError):
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))


@pytest.mark.parametrize(
    "mutation", ["hash", "parameters", "model", "profile", "seed", "extra", "version"]
)
def test_saved_manifest_rejects_content_or_request_drift(manifest_request, mutation):
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
    )
    raw = json.loads(manifest.model_dump_json())
    if mutation == "hash":
        raw["training_data_sha256"] = "0" * 64
    elif mutation == "parameters":
        raw["request"]["parameters"]["max_depth"] = 99
    elif mutation == "model":
        raw["request"]["training_preparation"]["model_family"] = "another_model"
    elif mutation == "profile":
        raw["request"]["training_preparation"]["training_profile_ref"] = "another.profile"
    elif mutation == "seed":
        raw["request"]["training_preparation"]["resource_profile"]["random_seed"] = 99
    elif mutation == "extra":
        raw["permit_training"] = True
    else:
        raw["contract_version"] = "unknown.version"
    with pytest.raises(ValueError):
        ml.load_ml_training_manifest(
            ml.MlPreparedTrainingManifest.model_validate_json(json.dumps(raw))
        )


def test_copied_objects_cannot_bypass_load_validation(manifest_request):
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
    )
    bad = manifest.request.model_copy(
        update={"data_limits": manifest.request.data_limits.model_copy(update={"max_rows": 1})}
    )
    with pytest.raises(ValueError, match="budget"):
        ml.load_ml_training_manifest(manifest.model_copy(update={"request": bad}))


def test_feature_order_uses_recipe_and_not_csv_order(tmp_path, manifest_request):
    source = tmp_path / "daily.csv"
    source.write_text(
        "structure_group,reaction_group,b,a,target,split\ns1,r1,10,1,2,train\ns2,r2,20,2,3,train\ns3,r3,30,3,4,validation\ns4,r4,40,4,5,test\n"
    )
    prep = manifest_request["training_preparation"]
    prep["input_preview"]["dataset_snapshot"]["feature_recipe"]["feature_columns"] = ["a", "b"]
    prep["input_preview"]["feature_spec"]["columns"] = ["a", "b"]
    prep["model_output_contract"]["feature_columns"] = ["a", "b"]
    manifest_request["data_limits"]["max_cells"] = 12
    _refreeze_payload(manifest_request, source)
    data = ml.load_ml_training_manifest(
        ml.compile_ml_training_manifest(
            ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
        )
    )
    assert data.feature_columns == ("a", "b")
    assert data.train.features == ((1.0, 10.0), (2.0, 20.0))
    rows = list(csv.DictReader(source.read_text().splitlines()))
    expected = hashlib.sha256(
        json.dumps(rows[0], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert data.train.row_sha256[0] == expected
    assert len(json.dumps(asdict(data))) > 0


def test_electrochemical_provenance_and_per_member_groups_reach_manifest(
    tmp_path, manifest_request
):
    helpers = runpy.run_path(str(Path(__file__).with_name("test_electrochemical_group_members.py")))
    rows = [
        helpers["_row_members"](
            "edge." + str(i), ("structure." + str(i) + ".a", "structure." + str(i) + ".b"), split
        )
        for i, split in enumerate(["train", "validation", "test"])
    ]
    snapshot = ml.freeze_dataset_snapshot(helpers["_grouped_request"](tmp_path, rows))
    preview = ml.prepare_ml_input_object_preview(
        ml.MlInputObjectPreviewRequest.model_validate_json(
            json.dumps(helpers["_input_request"](snapshot))
        )
    )
    preparation = HELPERS["training_payload"](preview)
    preparation.pop("metric_results")
    preparation["model_output_contract"]["target_column"] = "reaction_free_energy_ev"
    preparation["model_output_contract"]["feature_columns"] = ["potential_v", "ph"]
    manifest_request.update(training_preparation=preparation)
    manifest_request["data_limits"]["max_cells"] = 12
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
    )
    data = ml.load_ml_training_manifest(manifest)
    assert data.group_columns == ("reaction_edge_ref", "structure_identity_refs")
    assert data.train.features == ((0.0, 0.0),)
    assert data.train.targets == (2.0,)
    assert (
        len(manifest.request.training_preparation.input_preview.dataset_snapshot.label_provenance)
        == 3
    )
    # A scalar-only old snapshot cannot claim per-member group isolation.
    leaking = copy.deepcopy(rows)
    leaking[1] = helpers["_row_members"]("edge.1", ("structure.1.a", "structure.0.a"), "validation")
    legacy = helpers["_legacy_snapshot"](tmp_path, leaking)
    raw = manifest.model_dump(mode="json")
    raw["request"]["training_preparation"]["input_preview"]["dataset_snapshot"] = legacy.model_dump(
        mode="json"
    )
    raw["request"]["training_preparation"]["input_preview"]["split_spec"] = legacy.split_spec
    with pytest.raises(ValueError, match="split_leakage"):
        ml.MlPreparedTrainingManifest.model_validate_json(json.dumps(raw))


def test_interleaved_rows_preserve_frozen_order_and_holdout_values_are_withheld(
    tmp_path, manifest_request
):
    source = tmp_path / "daily.csv"
    source.write_text(
        "structure_group,reaction_group,feature,target,split\n"
        "s4,r4,unused,not-a-target,test\ns2,r2,2,3,train\n"
        "s3,r3,3,4,validation\ns1,r1,1,2,train\n"
    )
    _refreeze_payload(manifest_request, source)
    data = ml.load_ml_training_manifest(
        ml.compile_ml_training_manifest(
            ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
        )
    )
    assert data.train.source_row_indices == (1, 3)
    assert data.train.features == ((2.0,), (1.0,))
    assert data.validation.source_row_indices == (2,)
    assert data.excluded_splits == (("test", 1),)


@pytest.mark.parametrize("limit", ["max_dataset_bytes", "max_rows", "max_cells"])
def test_over_budget_stops_before_original_whole_snapshot_read(
    monkeypatch, manifest_request, limit
):
    manifest_request["data_limits"][limit] = 1
    original = Path.read_bytes

    def guard(path):
        if path.suffix == ".csv":
            pytest.fail("over-budget CSV read")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", guard)
    with pytest.raises(ValueError, match="budget"):
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_copied_parameters_do_not_silently_normalize_nonfinite_to_null(manifest_request, value):
    request = ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
    with pytest.raises(ValueError):
        ml.compile_ml_training_manifest(request.model_copy(update={"parameters": {"depth": value}}))


def test_change_between_snapshot_validation_and_projection_is_rejected(
    monkeypatch, tmp_path, manifest_request
):
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
    )
    source = tmp_path / "daily.csv"
    original = Path.open
    reads = 0

    def change(path, mode="r", *args, **kwargs):
        nonlocal reads
        if path == source and mode == "rb":
            reads += 1
            if reads == 2:
                with original(source, "w") as stream:
                    stream.write("changed between validation and projection")
        return original(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", change)
    with pytest.raises(ValueError, match="changed before numeric projection"):
        ml.load_ml_training_manifest(manifest)
    assert reads == 2


def test_engine_reports_unreadable_manifest_source_as_blocked(
    monkeypatch, tmp_path, manifest_request
):
    from chem_compute_core.contracts import CalculationTask, EngineFamily, GateStatus
    from chem_compute_ml.plugin import MlEngine

    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(manifest_request))
    )
    path = tmp_path / "training.json"
    path.write_text(manifest.model_dump_json())
    original = Path.open

    def deny(path, *args, **kwargs):
        if path.suffix == ".csv":
            raise PermissionError("synthetic unreadable frozen source")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny)
    task = CalculationTask(
        task_id="fixture.train",
        engine_family=EngineFamily.ML,
        method_profile_id="method.ml.fixture",
        input_refs=[str(path)],
    )
    gate = MlEngine().validate_task(task)
    assert gate.status == GateStatus.BLOCKED
    assert gate.blockers == ["synthetic unreadable frozen source"]
