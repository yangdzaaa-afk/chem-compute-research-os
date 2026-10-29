"""Archive-to-evaluator engineering path; no real model load, fit or predict."""

from __future__ import annotations

import importlib
import json
import os
import runpy
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

import chem_compute_ml as ml
from chem_compute_core import ArtifactStoreIntegrityError, ObjectStoreReadRequest
from chem_compute_ops import LocalArtifactStoreAdapter

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_random_forest_archive.py")))


@pytest.fixture
def validation_case(tmp_path, monkeypatch, request):
    archive, result, spec, calls = HELPERS["archive_case"].__wrapped__(tmp_path, monkeypatch)
    prep = spec.training_request.manifest.request.training_preparation.model_copy(
        update={"metrics": ["mae", "rmse"], "metric_directions": {}, "benchmark_metric_targets": {}}
    )
    manifest_request = spec.training_request.manifest.request
    if getattr(request, "param", None) == "electrochemical":
        helpers = runpy.run_path(
            str(Path(__file__).with_name("test_electrochemical_group_members.py"))
        )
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
        prep = prep.model_copy(
            update={
                "input_preview": preview,
                "model_output_contract": prep.model_output_contract.model_copy(
                    update={
                        "feature_columns": ("potential_v", "ph"),
                        "target_column": "reaction_free_energy_ev",
                    }
                ),
            }
        )
        manifest_request = manifest_request.model_copy(
            update={
                "data_limits": manifest_request.data_limits.model_copy(update={"max_cells": 12})
            }
        )
    manifest = ml.compile_ml_training_manifest(
        manifest_request.model_copy(update={"training_preparation": prep})
    )
    training = spec.training_request.model_copy(update={"manifest": manifest})
    result = ml.fit_ml_random_forest(training)
    spec = spec.model_copy(update={"training_request": training})
    document = archive.compile_ml_random_forest_archive(result, spec)
    archive_write = HELPERS["_write_request"](
        tmp_path, archive.canonical_ml_random_forest_archive_bytes(document)
    )
    # The original core port alone authorizes/writes all temporary fixture bytes.
    store = LocalArtifactStoreAdapter(archive_write.profile)
    written = archive.write_ml_random_forest_archive(archive_write, artifact_store=store)
    archive_read = _read_request(archive_write, written)
    recovered = archive.read_ml_random_forest_archive(
        archive_read, artifact_store=store, max_archive_bytes=1_000_000
    )
    model_write = archive_write.model_copy(
        update={
            "namespace_policy": archive_write.namespace_policy.model_copy(
                update={"allowed_prefixes": ("ml/",)}
            ),
            "object_key": f"ml/models/{sha256(recovered.model_bytes).hexdigest()}.skops",
            "content": recovered.model_bytes,
            "media_type": "application/x-skops",
            "role": "model",
            "idempotency_key": "fixture.model.1",
        }
    )
    model_written = store.write(model_write)
    return archive_read, _read_request(model_write, model_written), model_write, store, calls, spec


def _read_request(write, receipt):
    return ObjectStoreReadRequest(
        profile=write.profile,
        namespace_policy=write.namespace_policy,
        object_key=write.object_key,
        expected_sha256=receipt.content_sha256,
        expected_manifest_sha256=receipt.manifest_sha256,
    )


def test_archived_predictions_flow_through_original_store_and_evaluator(validation_case):
    adapter = importlib.import_module("chem_compute_ml.random_forest_validation")
    archive, model, template, store, calls, spec = validation_case
    output = adapter.prepare_ml_random_forest_validation_predictions(
        archive,
        model,
        artifact_store=store,
        max_archive_bytes=1_000_000,
        max_model_bytes=100_000,
        max_prediction_bytes=100_000,
    )
    payload = json.loads(output.content)
    assert payload["model_artifact_ref"] == output.model_artifact.artifact_id
    assert (
        payload["model_artifact_ref"]
        != spec.training_request.manifest.request.training_preparation.model_output_contract.model_artifact_ref
    )
    prediction_write = template.model_copy(
        update={
            "object_key": f"ml/validation/{sha256(output.content).hexdigest()}.json",
            "content": output.content,
            "media_type": "application/json",
            "role": "raw_output",
            "producing_run_id": spec.validation_run_id,
            "idempotency_key": "fixture.validation.1",
        }
    )
    written = store.write(prediction_write)
    request = adapter.MlRandomForestValidationRequest(
        contract_version="chem_compute_ml.random_forest_validation.v1",
        request_id="evaluation.synthetic.archive",
        archive_request=archive,
        model_request=model,
        prediction_request=_read_request(prediction_write, written),
        metric_names=("mae", "rmse"),
        max_archive_bytes=1_000_000,
        max_prediction_bytes=100_000,
        max_model_bytes=100_000,
        max_dataset_bytes=1_000_000,
        max_rows=4,
    )
    receipt = adapter.evaluate_ml_random_forest_validation(request, artifact_store=store)
    assert receipt.evaluation.metric_results == {"mae": 0.25, "rmse": 0.25}
    assert receipt.evaluation.model_execution_verified is False
    restored = adapter.MlRandomForestValidationReceipt.model_validate_json(
        receipt.model_dump_json()
    )
    assert (
        adapter.validate_ml_random_forest_validation_receipt(
            restored, artifact_store=LocalArtifactStoreAdapter(store.profile)
        )
        == receipt
    )
    assert [call[0] for call in calls] == ["fit", "predict", "fit", "predict", "serialize"]


def _prepared(case):
    archive, model, _, store, _, _ = case
    output = ml.prepare_ml_random_forest_validation_predictions(
        archive,
        model,
        artifact_store=store,
        max_archive_bytes=1_000_000,
        max_model_bytes=100_000,
        max_prediction_bytes=100_000,
    )
    return output


def _evaluation_request(case, *, content=None, metadata=None):
    archive, model, template, store, _, spec = case
    output = _prepared(case)
    content = output.content if content is None else content
    write = template.model_copy(
        update={
            "object_key": f"ml/validation/{sha256(content).hexdigest()}.json",
            "content": content,
            "media_type": "application/json",
            "role": "raw_output",
            "producing_run_id": spec.validation_run_id,
            "idempotency_key": "fixture.validation.2",
            **(metadata or {}),
        }
    )
    read = _read_request(write, store.write(write))
    return ml.MlRandomForestValidationRequest(
        contract_version="chem_compute_ml.random_forest_validation.v1",
        request_id="evaluation.synthetic.archive",
        archive_request=archive,
        model_request=model,
        prediction_request=read,
        metric_names=("mae", "rmse"),
        max_archive_bytes=1_000_000,
        max_prediction_bytes=100_000,
        max_model_bytes=100_000,
        max_dataset_bytes=1_000_000,
        max_rows=4,
    )


class ReadProbe:
    def __init__(self, store, *, role=None, transform=lambda receipt: receipt, failure=None):
        self.store = store
        self.profile_id = store.profile_id
        self.role = role
        self.transform = transform
        self.failure = failure
        self.calls = []

    def read(self, request):
        self.calls.append(request.object_key)
        receipt = self.store.read(request)
        if receipt.role == self.role:
            if self.failure:
                raise self.failure
            return self.transform(receipt)
        return receipt

    def write(self, request):
        raise AssertionError("read-only bridge must never write")


@pytest.mark.parametrize("change", ["digest", "bytes", "role", "media", "producer", "run"])
def test_other_model_cannot_be_substituted(validation_case, change):
    archive, model, template, store, _, _ = validation_case
    if change == "digest":
        model = model.model_copy(update={"expected_sha256": "0" * 64})
    else:
        edits = {
            "bytes": {"content": b"different model"},
            "role": {"role": "raw_output"},
            "media": {"media_type": "application/octet-stream"},
            "producer": {"producer_ref": "other"},
            "run": {"producing_run_id": "other"},
        }[change]
        write = template.model_copy(
            update={"object_key": "ml/models/other.skops", "idempotency_key": "other", **edits}
        )
        model = _read_request(write, store.write(write))
    probe = ReadProbe(store)
    with pytest.raises(ArtifactStoreIntegrityError):
        ml.prepare_ml_random_forest_validation_predictions(
            archive,
            model,
            artifact_store=probe,
            max_archive_bytes=1_000_000,
            max_model_bytes=100_000,
            max_prediction_bytes=100_000,
        )
    if change in {"digest", "bytes"}:
        assert probe.calls == [archive.object_key]


@pytest.mark.parametrize(
    "change",
    ["prediction", "row", "dataset", "recipe", "model", "run", "split", "interval", "whitespace"],
)
def test_stored_predictions_must_match_exported_archive_bytes(validation_case, change):
    payload = json.loads(_prepared(validation_case).content)
    if change == "prediction":
        payload["predictions"][0]["prediction"] = 999.0
    elif change == "row":
        payload["predictions"][0]["row_sha256"] = "0" * 64
    elif change == "dataset":
        payload["dataset_ref"] = "other"
    elif change == "recipe":
        payload["feature_recipe_ref"] = "other"
    elif change == "model":
        payload["model_artifact_ref"] = "planned.model.instead.of.actual"
    elif change == "run":
        payload["evaluation_run_id"] = "other"
    elif change == "split":
        payload["split_name"] = "test"
    elif change == "interval":
        payload["interval_spec"] = {"nominal_coverage": 0.95}
    content = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    if change == "whitespace":
        content += b"\n"
    request = _evaluation_request(validation_case, content=content)
    probe = ReadProbe(validation_case[3])
    with pytest.raises(ArtifactStoreIntegrityError, match="expected output digest"):
        ml.evaluate_ml_random_forest_validation(request, artifact_store=probe)
    assert probe.calls == [request.archive_request.object_key, request.model_request.object_key]


@pytest.mark.parametrize(
    "metadata",
    [
        {"role": "model"},
        {"media_type": "text/plain"},
        {"producer_ref": "other"},
        {"producing_run_id": "other"},
    ],
)
def test_prediction_metadata_binding_is_required(validation_case, metadata):
    request = _evaluation_request(validation_case, metadata=metadata)
    with pytest.raises(ArtifactStoreIntegrityError, match="receipt binding"):
        ml.evaluate_ml_random_forest_validation(
            request, artifact_store=ReadProbe(validation_case[3])
        )


@pytest.mark.parametrize("role", ["model", "raw_output"])
@pytest.mark.parametrize(
    "field",
    [
        "profile_id",
        "namespace_id",
        "object_key",
        "content_sha256",
        "manifest_sha256",
        "content",
        "integrity_verified",
        "artifact_receipt",
    ],
)
def test_invalid_port_return_never_reaches_original_evaluator(
    validation_case, monkeypatch, role, field
):
    request = _evaluation_request(validation_case)
    values = {
        "content_sha256": "0" * 64,
        "manifest_sha256": "0" * 64,
        "content": b"changed",
        "integrity_verified": 1,
    }

    def mutate(receipt):
        value = values.get(field, "other")
        if field == "artifact_receipt":
            value = receipt.artifact_receipt.model_copy(update={"role": "other"})
        return receipt.model_copy(update={field: value})

    adapter = importlib.import_module("chem_compute_ml.random_forest_validation")

    def never(request):
        raise AssertionError("bad port return must not reach evaluator")

    monkeypatch.setattr(adapter, "evaluate_ml_prediction_artifact", never)
    with pytest.raises(ArtifactStoreIntegrityError):
        ml.evaluate_ml_random_forest_validation(
            request, artifact_store=ReadProbe(validation_case[3], role=role, transform=mutate)
        )


@pytest.mark.parametrize(
    "field",
    [
        "sha256",
        "byte_size",
        "uri",
        "media_type",
        "role",
        "producer_ref",
        "producing_run_id",
        "artifact_id",
    ],
)
def test_model_artifact_metadata_is_bound(validation_case, field):
    archive, model, _, store, _, _ = validation_case
    value = {"sha256": "0" * 64, "byte_size": 0, "artifact_id": " "}.get(field, "other")
    probe = ReadProbe(
        store,
        role="model",
        transform=lambda receipt: receipt.model_copy(
            update={"artifact_receipt": receipt.artifact_receipt.model_copy(update={field: value})}
        ),
    )
    with pytest.raises(ArtifactStoreIntegrityError):
        ml.prepare_ml_random_forest_validation_predictions(
            archive,
            model,
            artifact_store=probe,
            max_archive_bytes=1_000_000,
            max_model_bytes=100_000,
            max_prediction_bytes=100_000,
        )


@pytest.mark.parametrize(
    "field",
    [
        "max_archive_bytes",
        "max_model_bytes",
        "max_prediction_bytes",
        "max_dataset_bytes",
        "max_rows",
    ],
)
def test_copied_invalid_request_budgets_precede_reads(validation_case, field):
    request = _evaluation_request(validation_case).model_copy(update={field: True})
    probe = ReadProbe(validation_case[3])
    with pytest.raises(ValueError):
        ml.evaluate_ml_random_forest_validation(request, artifact_store=probe)
    assert probe.calls == []


@pytest.mark.parametrize(
    "field",
    [
        "max_archive_bytes",
        "max_model_bytes",
        "max_prediction_bytes",
        "max_dataset_bytes",
        "max_rows",
    ],
)
def test_tighter_budgets_fail_at_the_relevant_reader(validation_case, field):
    request = _evaluation_request(validation_case).model_copy(update={field: 1})
    with pytest.raises(ValueError, match="budget"):
        ml.evaluate_ml_random_forest_validation(
            request, artifact_store=ReadProbe(validation_case[3])
        )


@pytest.mark.parametrize("metrics", [("mae",), ("rmse", "mae"), ("mae", "mae"), ("mae_ev",)])
def test_metrics_are_not_silently_renamed_or_reselected(validation_case, metrics):
    request = _evaluation_request(validation_case).model_copy(update={"metric_names": metrics})
    with pytest.raises(ValueError):
        ml.evaluate_ml_random_forest_validation(
            request, artifact_store=ReadProbe(validation_case[3])
        )


@pytest.mark.parametrize("field", ["model_request", "prediction_request"])
def test_cross_profile_requests_precede_reads(validation_case, field):
    request = _evaluation_request(validation_case)
    read = getattr(request, field)
    profile = read.profile.model_copy(update={"base_uri": read.profile.base_uri + "-other"})
    request = request.model_copy(update={field: read.model_copy(update={"profile": profile})})
    probe = ReadProbe(validation_case[3])
    with pytest.raises(ArtifactStoreIntegrityError, match="profile"):
        ml.evaluate_ml_random_forest_validation(request, artifact_store=probe)
    assert probe.calls == []


@pytest.mark.parametrize("role", ["model", "raw_output"])
def test_port_failure_does_not_retry_or_write(validation_case, role):
    request = _evaluation_request(validation_case)
    probe = ReadProbe(validation_case[3], role=role, failure=OSError("synthetic read failure"))
    with pytest.raises(OSError, match="synthetic"):
        ml.evaluate_ml_random_forest_validation(request, artifact_store=probe)
    expected = [request.archive_request.object_key, request.model_request.object_key]
    if role == "raw_output":
        expected.append(request.prediction_request.object_key)
    assert probe.calls == expected


@pytest.mark.parametrize(
    "change",
    [
        "metric",
        "nan",
        "flag",
        "digest",
        "request",
        "source",
        "missing_source",
        "model_file",
        "prediction_file",
    ],
)
def test_recovered_receipt_rechecks_content_and_sources(validation_case, tmp_path, change):
    request = _evaluation_request(validation_case)
    store = validation_case[3]
    receipt = ml.evaluate_ml_random_forest_validation(request, artifact_store=store)
    if change in {"metric", "nan", "flag"}:
        edit = (
            {"model_execution_verified": True}
            if change == "flag"
            else {
                "metric_results": {"mae": float("nan") if change == "nan" else 123.0, "rmse": 0.25}
            }
        )
        receipt = receipt.model_copy(
            update={"evaluation": receipt.evaluation.model_copy(update=edit)}
        )
    elif change == "digest":
        receipt = receipt.model_copy(update={"receipt_sha256": "0" * 64})
    elif change == "request":
        receipt = receipt.model_copy(
            update={"request": request.model_copy(update={"request_id": "other"})}
        )
    elif change in {"source", "missing_source"}:
        source = tmp_path / "daily.csv"
        if change == "source":
            source.write_bytes(b"changed")
        else:
            source.unlink()
    else:
        artifact = (
            receipt.evaluation.request.model_artifact
            if change == "model_file"
            else receipt.evaluation.request.prediction_artifact
        )
        Path(artifact.uri.removeprefix("file://")).write_bytes(b"changed")
    with pytest.raises((ValueError, OSError, ArtifactStoreIntegrityError)):
        ml.validate_ml_random_forest_validation_receipt(receipt, artifact_store=ReadProbe(store))


def test_restore_source_after_failed_replay_can_resume(validation_case, tmp_path):
    request = _evaluation_request(validation_case)
    receipt = ml.evaluate_ml_random_forest_validation(request, artifact_store=validation_case[3])
    source = tmp_path / "daily.csv"
    original = source.read_bytes()
    source.write_bytes(b"changed")
    with pytest.raises(ValueError):
        ml.validate_ml_random_forest_validation_receipt(receipt, artifact_store=validation_case[3])
    source.write_bytes(original)
    assert (
        ml.validate_ml_random_forest_validation_receipt(
            receipt, artifact_store=ReadProbe(validation_case[3])
        )
        == receipt
    )


def test_source_change_after_port_reads_is_caught_by_original_evaluator(validation_case, tmp_path):
    request = _evaluation_request(validation_case)

    def change_source(receipt):
        (tmp_path / "daily.csv").write_bytes(b"changed between readers")
        return receipt

    probe = ReadProbe(validation_case[3], role="raw_output", transform=change_source)
    with pytest.raises(ValueError):
        ml.evaluate_ml_random_forest_validation(request, artifact_store=probe)


def test_new_source_process_replays_without_model_dependencies(validation_case, tmp_path):
    receipt = ml.evaluate_ml_random_forest_validation(
        _evaluation_request(validation_case), artifact_store=validation_case[3]
    )
    path = tmp_path / "receipt.json"
    path.write_text(receipt.model_dump_json())
    script = tmp_path / "replay.py"
    script.write_text("""
import importlib.abc, sys
from pathlib import Path
class RejectModelImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'skops', 'sklearn'}: raise AssertionError('no model execution')
sys.meta_path.insert(0, RejectModelImports())
from chem_compute_ml import MlRandomForestValidationReceipt, validate_ml_random_forest_validation_receipt
from chem_compute_ops import LocalArtifactStoreAdapter
receipt = MlRandomForestValidationReceipt.model_validate_json(Path(sys.argv[1]).read_bytes())
restored = validate_ml_random_forest_validation_receipt(receipt, artifact_store=LocalArtifactStoreAdapter(receipt.request.archive_request.profile))
assert restored == receipt
assert restored.evaluation.metric_results == {'mae': 0.25, 'rmse': 0.25}
assert restored.evaluation.model_execution_verified is False
print(restored.receipt_sha256)
""")
    result = subprocess.run(
        [sys.executable, str(script), str(path)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == receipt.receipt_sha256


@pytest.mark.parametrize("validation_case", ["electrochemical"], indirect=True)
def test_electrochemical_sources_and_structure_members_reach_original_evaluator(validation_case):
    request = _evaluation_request(validation_case)
    receipt = ml.evaluate_ml_random_forest_validation(
        request, artifact_store=ReadProbe(validation_case[3])
    )
    snapshot = validation_case[
        5
    ].training_request.manifest.request.training_preparation.input_preview.dataset_snapshot
    assert receipt.evaluation.request.dataset_snapshot == snapshot
    assert snapshot.group_columns == ("reaction_edge_ref", "structure_identity_refs")
    assert len(snapshot.label_provenance) == 3
    assert receipt.evaluation.metric_results == {"mae": 1.75, "rmse": 1.75}
    assert len(receipt.evaluation.row_sha256) == 1
    assert receipt.evaluation.request.split_name == "validation"
    restored = ml.MlRandomForestValidationReceipt.model_validate_json(receipt.model_dump_json())
    assert (
        ml.validate_ml_random_forest_validation_receipt(restored, artifact_store=validation_case[3])
        == receipt
    )


@pytest.mark.parametrize("field", ["max_model_bytes", "max_prediction_bytes"])
def test_public_export_budget_types_precede_any_read(validation_case, field):
    archive, model, _, store, _, _ = validation_case
    probe = ReadProbe(store)
    budgets = {
        "max_archive_bytes": 1_000_000,
        "max_model_bytes": 100_000,
        "max_prediction_bytes": 100_000,
        field: True,
    }
    with pytest.raises(ValueError, match="budget invalid"):
        ml.prepare_ml_random_forest_validation_predictions(
            archive, model, artifact_store=probe, **budgets
        )
    assert probe.calls == []


def test_exact_export_byte_budgets_and_json_request_replay(validation_case):
    archive, model, _, store, _, _ = validation_case
    output = _prepared(validation_case)
    repeated = ml.prepare_ml_random_forest_validation_predictions(
        archive,
        model,
        artifact_store=ReadProbe(store),
        max_archive_bytes=1_000_000,
        max_model_bytes=output.model_artifact.byte_size,
        max_prediction_bytes=len(output.content),
    )
    assert repeated == output
    request = _evaluation_request(validation_case)
    restored = ml.MlRandomForestValidationRequest.model_validate_json(request.model_dump_json())
    assert ml.evaluate_ml_random_forest_validation(
        restored, artifact_store=ReadProbe(store)
    ) == ml.evaluate_ml_random_forest_validation(request, artifact_store=store)


def test_native_boolean_metric_cannot_be_normalized_on_receipt_replay(validation_case):
    request = _evaluation_request(validation_case)
    receipt = ml.evaluate_ml_random_forest_validation(request, artifact_store=validation_case[3])
    copied = receipt.model_copy(
        update={
            "evaluation": receipt.evaluation.model_copy(
                update={"metric_results": {"mae": False, "rmse": 0.25}}
            )
        }
    )
    with pytest.raises(ValueError, match="receipt drift"):
        ml.validate_ml_random_forest_validation_receipt(
            copied, artifact_store=ReadProbe(validation_case[3])
        )
