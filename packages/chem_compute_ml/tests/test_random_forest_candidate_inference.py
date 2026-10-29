"""Candidate inference adapter tests use synthetic archives and fake trees only."""

from __future__ import annotations

import csv
import io
import json
import os
import runpy
import subprocess
import sys
import warnings
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.local_engine_files import local_reference_path

import chem_compute_ml as ml
from chem_compute_core import ObjectStoreWriteStatus
from chem_compute_ops import LocalArtifactStoreAdapter

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_random_forest_restore.py")))
HANDOFF = HELPERS["HELPERS"]


@pytest.fixture
def restoration_case(tmp_path, monkeypatch, request):
    parameter = getattr(request, "param", None)
    helpers = HELPERS
    while "training_manifest" not in helpers:
        helpers = helpers["HELPERS"]
    if parameter == "single_tree":
        original = helpers["training_manifest"].__wrapped__

        def manifest(path):
            existing = original(path)
            params = {**existing.request.parameters, "n_estimators": 1}
            return ml.compile_ml_training_manifest(
                existing.request.model_copy(update={"parameters": params})
            )

        monkeypatch.setitem(helpers, "training_manifest", SimpleNamespace(__wrapped__=manifest))
    elif parameter == "with_unit":
        daily = helpers["HELPERS"]
        original_payload = daily["daily_input_payload"]

        def payload(*args, **kwargs):
            value = original_payload(*args, **kwargs)
            value["target_spec"]["unit"] = "eV"
            return value

        monkeypatch.setitem(daily, "daily_input_payload", payload)
    return HELPERS["restoration_case"].__wrapped__(tmp_path, monkeypatch, request)


@pytest.fixture
def inference_case(restoration_case, tmp_path, monkeypatch):
    restoration, case, fake = restoration_case
    context, _ = HANDOFF["_candidate_request"](tmp_path, restoration.handoff_receipt)
    for key in ("evaluation_receipt", "prediction_artifact"):
        del context[key]
    context.update(
        contract_version="chem_compute_ml.random_forest_candidate_inference.v1",
        restoration_request=restoration,
        inference_profile_ref="method.ml.random-forest-candidate-inference.v1",
        uncertainty_profile_ref="method.ml.random-forest-tree-dispersion.v1",
        selection_profile_ref="method.ml.random-forest-uncertainty-sampling.v1",
        acquisition_function="uncertainty_sampling",
        max_feature_values=100,
        max_tree_prediction_values=1000,
    )
    request = ml.MlRandomForestCandidateInferenceRequest(**context)
    fake.predict_calls = []
    fake.outputs = None

    def transform(model):
        for index, tree in enumerate(model.estimators_):
            tree.fixture_index = index
        return model

    def predict(tree, features):
        fake.predict_calls.append((tree.fixture_index, [list(row) for row in features]))
        if fake.outputs is not None:
            return fake.outputs(tree, features)
        return [sum(row) * (tree.fixture_index + 1) for row in features]

    fake.transform = transform
    monkeypatch.setattr(fake.backend.tree_type, "predict", predict, raising=False)
    return request, case, fake


def _execute(case):
    return ml.infer_ml_random_forest_candidates(case[0], artifact_store=case[1][3])


def _save(case, receipt):
    template = case[1][2]
    write = template.model_copy(
        update={
            "object_key": "ml/training-archives/candidate-predictions.json",
            "content": receipt.prediction_bytes,
            "media_type": "application/json",
            "role": "raw_output",
            "producing_run_id": receipt.request.inference_run_id,
            "idempotency_key": "fixture.candidate.predictions",
        }
    )
    saved = case[1][3].write(write)
    assert saved.status == ObjectStoreWriteStatus.STORED
    return saved.artifact_receipt


def _rewrite_pool(inference_case, rows, columns=None):
    request, case, fake = inference_case
    path = local_reference_path(request.pool_artifact.uri)
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=columns or list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    raw = stream.getvalue().encode()
    path.write_bytes(raw)
    artifact = request.pool_artifact.model_copy(
        update={"sha256": sha256(raw).hexdigest(), "byte_size": len(raw)}
    )
    return request.model_copy(update={"pool_artifact": artifact}), case, fake


def _pool_rows(case):
    return list(
        csv.DictReader(io.StringIO(local_reference_path(case[0].pool_artifact.uri).read_text()))
    )


def test_restored_forest_candidate_inference_is_available():
    assert callable(getattr(ml, "infer_ml_random_forest_candidates", None)), (
        "restored model cannot yet generate importable candidate predictions"
    )


@pytest.mark.parametrize("restoration_case", [None, "electrochemical"], indirect=True)
def test_fresh_restore_predict_save_import_rank_and_readonly_replay(inference_case, tmp_path):
    from statistics import fmean, pstdev

    request, case, fake = inference_case
    before = len(case[4])
    receipt = _execute(inference_case)
    assert len(fake.predict_calls) == receipt.restoration_receipt.tree_count
    assert case[4][before:] == []  # no fit, validation predict or serialization
    for row, features in zip(receipt.predictions, fake.predict_calls[0][1], strict=True):
        values = [sum(features) * (i + 1) for i in range(len(fake.predict_calls))]
        assert row.prediction == fmean(values)
        assert row.uncertainty == row.score == pstdev(values)
    assert receipt.predictions[1].uncertainty > receipt.predictions[0].uncertainty
    assert receipt.model_execution_verified is receipt.uncertainty_calibrated is False
    artifact = _save(inference_case, receipt)
    persisted = tmp_path / "inference-receipt.json"
    persisted.write_text(receipt.model_dump_json())
    restored = ml.MlRandomForestCandidateInferenceReceipt.model_validate_json(persisted.read_text())
    backend_calls = list(fake.calls)
    predicts = list(fake.predict_calls)
    source_files = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    store = LocalArtifactStoreAdapter(case[3].profile)
    assert (
        ml.validate_ml_random_forest_candidate_inference_receipt(restored, artifact_store=store)
        == receipt
    )
    imported = ml.import_ml_random_forest_candidate_inference(
        restored, artifact, artifact_store=store
    )
    assert receipt.receipt_sha256 in imported.source_refs
    assert receipt.restoration_receipt.receipt_sha256 in imported.source_refs
    bridge = ml.build_ml_active_learning_bridge(
        HANDOFF["_ranking"](request.restoration_request.handoff_receipt, imported)
    )
    assert bridge.campaign_task_proposals[0].candidate_ref == receipt.predictions[1].candidate_ref
    assert fake.calls == backend_calls
    assert fake.predict_calls == predicts
    assert source_files == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


@pytest.mark.parametrize("restoration_case", ["electrochemical"], indirect=True)
def test_features_follow_frozen_recipe_not_csv_header_order(inference_case):
    rows = _pool_rows(inference_case)
    rows[0].update(potential_v="-0.75", ph="13")
    rows[1].update(potential_v="0.25", ph="7")
    columns = list(reversed(list(rows[0])))
    inference_case = _rewrite_pool(inference_case, rows, columns)
    _execute(inference_case)
    assert inference_case[2].predict_calls[0][1] == [[-0.75, 13.0], [0.25, 7.0]]


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "1e39", "-1e39", "", "words"])
def test_invalid_features_fail_before_model_load(inference_case, value):
    rows = _pool_rows(inference_case)
    feature = inference_case[
        0
    ].restoration_request.handoff_receipt.registry_package.feature_schema.feature_columns[0]
    rows[0][feature] = value
    inference_case = _rewrite_pool(inference_case, rows)
    with pytest.raises(ValueError):
        _execute(inference_case)
    assert inference_case[2].calls == inference_case[2].predict_calls == []


@pytest.mark.parametrize(
    "change",
    [
        "duplicate",
        "empty_id",
        "trim_id",
        "identity",
        "empty_identity",
        "missing_feature",
        "target",
        "split",
        "empty",
    ],
)
def test_original_pool_requirements_hold_before_load(inference_case, change):
    request = inference_case[0]
    rows = _pool_rows(inference_case)
    columns = list(rows[0])
    if change == "duplicate":
        rows[1]["candidate_ref"] = rows[0]["candidate_ref"]
    elif change == "empty_id":
        rows[0]["candidate_ref"] = ""
    elif change == "trim_id":
        rows[0]["candidate_ref"] += " "
    elif change in {"identity", "empty_identity"}:
        rows[0]["structure_ref"] = " padding" if change == "identity" else ""
    elif change == "missing_feature":
        name = request.restoration_request.handoff_receipt.registry_package.feature_schema.feature_columns[
            0
        ]
        columns.remove(name)
        for row in rows:
            del row[name]
    elif change in {"target", "split"}:
        snapshot = request.restoration_request.handoff_receipt.request.validation_receipt.evaluation.request.dataset_snapshot
        name = (
            snapshot.feature_recipe.target_column
            if change == "target"
            else snapshot.split_strategy.split_column
        )
        columns.append(name)
        for row in rows:
            row[name] = "1"
    else:
        rows = []
    inference_case = _rewrite_pool(inference_case, rows, columns)
    with pytest.raises(ValueError):
        _execute(inference_case)
    assert inference_case[2].calls == inference_case[2].predict_calls == []


@pytest.mark.parametrize(
    "field",
    ["max_candidates", "max_feature_values", "max_tree_prediction_values", "max_pool_bytes"],
)
def test_accepted_input_budgets_apply_before_load(inference_case, field):
    request, case, fake = inference_case
    with pytest.raises(ValueError, match="budget"):
        ml.infer_ml_random_forest_candidates(
            request.model_copy(update={field: 1}), artifact_store=case[3]
        )
    assert fake.calls == fake.predict_calls == []


@pytest.mark.parametrize(
    "field",
    [
        "max_candidates",
        "max_feature_values",
        "max_tree_prediction_values",
        "max_pool_bytes",
        "max_prediction_bytes",
    ],
)
@pytest.mark.parametrize("value", [True, 0, -1])
def test_invalid_native_budget_rejected(inference_case, field, value):
    request, case, fake = inference_case
    with pytest.raises(ValueError):
        ml.infer_ml_random_forest_candidates(
            request.model_copy(update={field: value}), artifact_store=case[3]
        )
    assert fake.calls == fake.predict_calls == []


@pytest.mark.parametrize(
    "output",
    [
        [0.0],
        [0.0, 1.0, 2.0],
        [float("nan"), 1.0],
        [float("inf"), 1.0],
        [True, 1.0],
        ["1", 1.0],
        [[1.0], [2.0]],
    ],
)
def test_tree_output_errors_stop_without_retry_or_partial_result(inference_case, output):
    inference_case[2].outputs = lambda tree, x: output
    with pytest.raises(ValueError):
        _execute(inference_case)
    assert len(inference_case[2].predict_calls) == 1
    assert len([c for c in inference_case[2].calls if c[0] == "loads"]) == 1


@pytest.mark.parametrize("failure", ["exception", "warning", "overflow"])
def test_tree_runtime_failure_aborts(inference_case, failure):
    def output(tree, x):
        if failure == "exception":
            raise RuntimeError("synthetic predict failure")
        if failure == "warning":
            warnings.warn("synthetic predict warning", UserWarning, stacklevel=2)
        return [1e308 for _ in x]

    inference_case[2].outputs = output
    with pytest.raises((RuntimeError, UserWarning, OverflowError)):
        _execute(inference_case)


def test_constant_tree_predictions_have_zero_dispersion_without_calibration(inference_case):
    inference_case[2].outputs = lambda tree, x: [-2.0 for _ in x]
    receipt = _execute(inference_case)
    assert all(
        row.prediction == -2.0 and row.score == row.uncertainty == 0.0
        for row in receipt.predictions
    )
    assert receipt.uncertainty_calibrated is False


@pytest.mark.parametrize("restoration_case", ["single_tree"], indirect=True)
def test_single_original_tree_is_valid_with_zero_population_dispersion(inference_case):
    receipt = _execute(inference_case)
    assert len(inference_case[2].predict_calls) == receipt.restoration_receipt.tree_count == 1
    assert all(row.score == row.uncertainty == 0.0 for row in receipt.predictions)
    assert receipt.uncertainty_calibrated is False


@pytest.mark.parametrize("restoration_case", ["with_unit"], indirect=True)
def test_original_explicit_target_unit_is_preserved(inference_case):
    assert _execute(inference_case).request.target_unit == "eV"


@pytest.mark.parametrize("restoration_case", ["with_unit"], indirect=True)
def test_original_explicit_target_unit_disagreement_fails_before_loading(inference_case):
    request, case, fake = inference_case
    with pytest.raises(ValueError, match="target unit"):
        ml.infer_ml_random_forest_candidates(
            request.model_copy(update={"target_unit": "meV", "score_unit": "meV"}),
            artifact_store=case[3],
        )
    assert fake.calls == []


@pytest.mark.parametrize("source", ["pool", "dataset"])
def test_source_change_during_predict_is_rejected(inference_case, source):
    request, _, fake = inference_case
    snapshot = request.restoration_request.handoff_receipt.request.validation_receipt.evaluation.request.dataset_snapshot
    path = local_reference_path(
        request.pool_artifact.uri if source == "pool" else snapshot.source_hashes[0].source_path
    )
    original = path.read_bytes()

    def output(tree, x):
        path.write_bytes(b"changed during synthetic inference")
        return [1.0 for _ in x]

    fake.outputs = output
    with pytest.raises((ValueError, FileNotFoundError)):
        _execute(inference_case)
    path.write_bytes(original)
    fake.outputs = None
    assert _execute(inference_case).predictions


def test_output_byte_budget_rejects_complete_result(inference_case):
    request, case, _ = inference_case
    with pytest.raises(ValueError, match="prediction byte budget"):
        ml.infer_ml_random_forest_candidates(
            request.model_copy(update={"max_prediction_bytes": 1}), artifact_store=case[3]
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("inference_profile_ref", "other.method"),
        ("uncertainty_profile_ref", "calibrated.interval"),
        ("selection_profile_ref", "expected.improvement"),
        ("acquisition_function", "expected_improvement"),
        ("score_unit", "other.unit"),
        ("request_id", " padded"),
        ("identity_columns", ("candidate_ref",)),
        ("identity_columns", ("structure_ref", "structure_ref")),
    ],
)
def test_explicit_methods_and_context_cannot_drift(inference_case, field, value):
    request, case, fake = inference_case
    with pytest.raises(ValueError):
        ml.infer_ml_random_forest_candidates(
            request.model_copy(update={field: value}), artifact_store=case[3]
        )
    assert fake.calls == []


def test_explicit_label_roles_and_known_label_exclusion_reuse_original_ranking(inference_case):
    request, case, _ = inference_case
    rows = _pool_rows(inference_case)
    # The ordinary frozen fixture contains structure_group=s1, reaction_group=r1.
    rows[0].update(structure_ref="s1", reaction_ref="r1")
    request, _, _ = _rewrite_pool(inference_case, rows)
    request = request.model_copy(
        update={
            "label_identity_spec": ml.MlCandidateLabelIdentitySpec(
                reaction_column="reaction_ref", structure_columns=("structure_ref",)
            ),
            "known_label_exclusion": ml.MlKnownLabelExclusionSpec(
                method_profile_ref="method.ml.known-label-exclusion.v1",
                strategy="exact_csv_key",
                column_pairs={"structure_group": "structure_ref", "reaction_group": "reaction_ref"},
                max_match_references=20,
                source_refs=("source.synthetic.exclusion",),
            ),
        }
    )
    inference_case = request, case, inference_case[2]
    receipt = _execute(inference_case)
    imported = ml.import_ml_random_forest_candidate_inference(
        receipt, _save(inference_case, receipt), artifact_store=case[3]
    )
    assert len(imported.candidate_scores) == 2
    assert len(imported.exclusions) == 1
    assert imported.exclusions[0].candidate_ref == rows[0]["candidate_ref"]
    assert len(imported.eligible_candidate_scores) == 1
    bridge = ml.build_ml_active_learning_bridge(
        HANDOFF["_ranking"](request.restoration_request.handoff_receipt, imported)
    )
    assert len(bridge.campaign_task_proposals) == 1
    assert bridge.campaign_task_proposals[0].candidate_ref == rows[1]["candidate_ref"]
    assert (
        receipt.receipt_sha256
        in bridge.campaign_task_proposals[0].prediction_provenance.source_refs
    )


@pytest.mark.parametrize("source", ["pool", "dataset", "model"])
def test_saved_receipt_recovery_rechecks_sources_without_model_load(inference_case, source):
    receipt = _execute(inference_case)
    artifact = _save(inference_case, receipt)
    request, case, fake = inference_case
    evaluation = request.restoration_request.handoff_receipt.request.validation_receipt.evaluation
    path = local_reference_path(
        {
            "pool": request.pool_artifact.uri,
            "dataset": evaluation.request.dataset_snapshot.source_hashes[0].source_path,
            "model": evaluation.request.model_artifact.uri,
        }[source]
    )
    original = path.read_bytes()
    calls = list(fake.calls)
    path.write_bytes(original + b"drift")
    with pytest.raises((ValueError, OSError)):
        ml.import_ml_random_forest_candidate_inference(receipt, artifact, artifact_store=case[3])
    assert fake.calls == calls
    path.write_bytes(original)
    assert ml.import_ml_random_forest_candidate_inference(
        receipt, artifact, artifact_store=case[3]
    ).candidate_scores


def test_original_artifact_write_control_still_rejects_missing_ticket(inference_case):
    receipt = _execute(inference_case)
    write = inference_case[1][2].model_copy(
        update={
            "object_key": "ml/training-archives/no-ticket.json",
            "content": receipt.prediction_bytes,
            "authorization_ticket": None,
            "media_type": "application/json",
            "role": "raw_output",
            "producing_run_id": receipt.request.inference_run_id,
        }
    )
    saved = inference_case[1][3].write(write)
    assert saved.status != ObjectStoreWriteStatus.STORED


@pytest.mark.parametrize(
    "change",
    [
        "row_id",
        "row_hash",
        "prediction",
        "score",
        "uncertainty",
        "order",
        "count",
        "digest",
        "restoration",
        "verified",
        "calibrated",
    ],
)
def test_saved_receipt_drift_never_executes_model(inference_case, change):
    receipt = _execute(inference_case)
    calls = list(inference_case[2].calls)
    rows = list(receipt.predictions)
    if change in {"row_id", "row_hash", "prediction", "score", "uncertainty"}:
        name, value = {
            "row_id": ("candidate_ref", "wrong"),
            "row_hash": ("candidate_row_sha256", "0" * 64),
            "prediction": ("prediction", 9.0),
            "score": ("score", 99.0),
            "uncertainty": ("uncertainty", 99.0),
        }[change]
        rows[0] = rows[0].model_copy(update={name: value})
        receipt = receipt.model_copy(update={"predictions": tuple(rows)})
    elif change in {"order", "count"}:
        receipt = receipt.model_copy(
            update={"predictions": tuple(reversed(rows)) if change == "order" else tuple(rows[:1])}
        )
    elif change == "digest":
        receipt = receipt.model_copy(update={"prediction_sha256": "0" * 64})
    elif change == "restoration":
        receipt = receipt.model_copy(
            update={
                "restoration_receipt": receipt.restoration_receipt.model_copy(
                    update={"tree_count": 999}
                )
            }
        )
    else:
        receipt = receipt.model_copy(
            update={
                "model_execution_verified"
                if change == "verified"
                else "uncertainty_calibrated": True
            }
        )
    with pytest.raises(ValueError):
        ml.validate_ml_random_forest_candidate_inference_receipt(
            receipt, artifact_store=inference_case[1][3]
        )
    assert inference_case[2].calls == calls


def test_saved_bytes_must_equal_generated_document_even_with_valid_new_digest(
    inference_case, tmp_path
):
    receipt = _execute(inference_case)
    content = json.loads(receipt.prediction_bytes)
    content["predictions"][0]["prediction"] += 1
    path = tmp_path / "different-but-valid.json"
    path.write_text(json.dumps(content))
    artifact = HANDOFF["CANDIDATES"]["HELPERS"]["_artifact"](
        path, "different.predictions", "raw_output", receipt.request.inference_run_id
    )
    from chem_compute_core.contracts import ArtifactReceipt

    with pytest.raises(ValueError, match="saved prediction bytes mismatch"):
        ml.import_ml_random_forest_candidate_inference(
            receipt, ArtifactReceipt.model_validate(artifact), artifact_store=inference_case[1][3]
        )


def test_json_recovery_in_new_source_process_never_imports_model_libraries(
    inference_case, tmp_path
):
    receipt = _execute(inference_case)
    artifact = _save(inference_case, receipt)
    state = tmp_path / "replay.json"
    state.write_text(
        json.dumps(
            {
                "receipt": receipt.model_dump(mode="json"),
                "artifact": artifact.model_dump(mode="json"),
                "profile": inference_case[1][3].profile.model_dump(mode="json"),
            }
        )
    )
    script = tmp_path / "replay.py"
    script.write_text("""import importlib.abc, json, sys
from pathlib import Path
class RejectModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"sklearn", "skops"}:
            raise AssertionError("read-only recovery imported model backend")
sys.meta_path.insert(0, RejectModels())
import chem_compute_ml as ml
from chem_compute_core import ObjectStoreProfile
from chem_compute_core.contracts import ArtifactReceipt
from chem_compute_ops import LocalArtifactStoreAdapter
state=json.loads(Path(sys.argv[1]).read_text())
receipt=ml.MlRandomForestCandidateInferenceReceipt.model_validate_json(json.dumps(state["receipt"]))
store=LocalArtifactStoreAdapter(ObjectStoreProfile.model_validate_json(json.dumps(state["profile"])))
result=ml.import_ml_random_forest_candidate_inference(receipt, ArtifactReceipt.model_validate(state["artifact"]), artifact_store=store)
assert len(result.candidate_scores)==2
assert not result.model_execution_verified and not result.uncertainty_calibrated
print(receipt.receipt_sha256)
""")
    result = subprocess.run(
        [sys.executable, str(script), str(state)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == receipt.receipt_sha256
