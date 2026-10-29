"""Synthetic archive-to-candidate handoff, without real model execution."""

from __future__ import annotations

import csv
import io
import json
import os
import runpy
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import ClaimEligibility, EvidenceLevel

import chem_compute_ml as ml
from chem_compute_core import ArtifactStoreIntegrityError
from chem_compute_ops import LocalArtifactStoreAdapter


def test_archived_validation_handoff_is_available():
    assert callable(getattr(ml, "compile_ml_random_forest_handoff", None)), (
        "explicit planned-to-stored model handoff is missing"
    )


HELPERS = runpy.run_path(str(Path(__file__).with_name("test_random_forest_validation.py")))
CANDIDATES = runpy.run_path(str(Path(__file__).with_name("test_candidate_predictions.py")))


@pytest.fixture
def handoff_case(tmp_path, monkeypatch, request):
    case = HELPERS["validation_case"].__wrapped__(tmp_path, monkeypatch, request)
    evaluation_request = HELPERS["_evaluation_request"](case)
    validation = ml.evaluate_ml_random_forest_validation(evaluation_request, artifact_store=case[3])
    handoff_request = ml.MlRandomForestHandoffRequest(
        contract_version="chem_compute_ml.random_forest_handoff.v1",
        request_id="handoff.synthetic",
        validation_receipt=validation,
    )
    return handoff_request, case


def _compile(case, *, artifact_store=None):
    request, original = case
    return ml.compile_ml_random_forest_handoff(
        request, artifact_store=artifact_store or original[3]
    )


def _candidate_request(tmp_path, receipt):
    """Synthetic transferred results for the actual handoff model and snapshot."""
    evaluation = receipt.request.validation_receipt.evaluation
    snapshot = evaluation.request.dataset_snapshot
    pool = tmp_path / "handoff-pool.csv"
    rows = [
        {
            "candidate_ref": f"new.candidate.{i}",
            "structure_ref": f"new.structure.{i}",
            "reaction_ref": f"new.reaction.{i}",
            **{name: str(i + 1) for name in snapshot.feature_recipe.feature_columns},
        }
        for i in range(2)
    ]
    content = io.StringIO()
    writer = csv.DictWriter(content, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    pool.write_text(content.getvalue())
    artifact = CANDIDATES["HELPERS"]["_artifact"]
    request = {
        "request_id": "import.handoff.candidates",
        "evaluation_receipt": evaluation.model_dump(mode="json"),
        "candidate_pool_ref": "pool.handoff",
        "benchmark_id": "benchmark.handoff",
        "pool_artifact": artifact(pool, "handoff.pool", "input", "run.pool"),
        "inference_run_id": "run.inference.fixture",
        "inference_profile_ref": "inference.synthetic.v1",
        "uncertainty_profile_ref": "uncertainty.synthetic.v1",
        "selection_profile_ref": "selection.synthetic.v1",
        "acquisition_function": "expected_improvement",
        "target_unit": "eV",
        "score_unit": "eV",
        "identity_columns": ["structure_ref", "reaction_ref"],
        "max_pool_bytes": 100_000,
        "max_prediction_bytes": 100_000,
        "max_candidates": 10,
        "source_refs": ["source.synthetic.handoff.candidates"],
    }
    hashed = CANDIDATES["HELPERS"]["_sha"]
    payload = {
        "contract_version": "chem_compute_ml.candidate_predictions.v1",
        **{
            k: request[k]
            for k in (
                "candidate_pool_ref",
                "benchmark_id",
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
        "pool_artifact_ref": request["pool_artifact"]["artifact_id"],
        "pool_sha256": request["pool_artifact"]["sha256"],
        "evaluation_receipt_sha256": evaluation.receipt_sha256,
        "dataset_ref": snapshot.dataset_id,
        "dataset_content_hash": snapshot.content_hash,
        "dataset_validation_sha256": hashed(snapshot.model_dump(mode="json")),
        "feature_recipe_ref": snapshot.feature_recipe.recipe_id,
        "feature_recipe_sha256": hashed(snapshot.feature_recipe.model_dump(mode="json")),
        "target_column": snapshot.feature_recipe.target_column,
        "model_artifact_ref": evaluation.request.model_artifact.artifact_id,
        "model_sha256": evaluation.request.model_artifact.sha256,
        "training_run_id": evaluation.request.training_run_id,
        "training_profile_ref": evaluation.request.training_profile_ref,
        "uncertainty_kind": "standard_deviation",
        "predictions": [
            {
                "candidate_ref": row["candidate_ref"],
                "candidate_row_sha256": hashed(row),
                "prediction": -0.5 + i,
                "score": 0.8 + i * 0.1,
                "uncertainty": 0.2 + i * 0.1,
            }
            for i, row in enumerate(rows)
        ],
    }
    CANDIDATES["rewrite_candidates"](request, payload, tmp_path)
    return request, payload


def _ranking(receipt, candidate):
    return ml.MlActiveLearningBridgeRequest(
        request_id="ranking.handoff",
        training_preview=receipt.training_preview,
        candidate_pool_ref=candidate.request.candidate_pool_ref,
        benchmark_payload=candidate.benchmark_payload,
        acquisition_function=candidate.request.acquisition_function,
        top_k=2,
        selection_criteria=(
            ml.MlActiveLearningSelectionCriterion(
                criterion_id="criterion.handoff",
                acquisition_function=candidate.request.acquisition_function,
                score_field="score",
                uncertainty_field="uncertainty",
                direction="descending",
                evidence_refs=[candidate.receipt_sha256],
                rationale="synthetic transferred scores",
            ),
        ),
        candidate_predictions=candidate,
        source_refs=[receipt.receipt_sha256],
    )


@pytest.mark.parametrize("handoff_case", [None, "electrochemical"], indirect=True)
def test_original_archive_to_registry_and_candidate_ranking(handoff_case, tmp_path):
    request, case = handoff_case
    store, calls, spec = case[3:]
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    call_count = len(calls)
    probe = HELPERS["ReadProbe"](store)
    receipt = _compile(handoff_case, artifact_store=probe)
    assert len(probe.calls) == 3  # one original archive/model/prediction read each
    evaluation = request.validation_receipt.evaluation
    actual = evaluation.request.model_artifact
    preparation = spec.training_request.manifest.request.training_preparation
    original_contract = preparation.model_output_contract
    assert original_contract.model_artifact_ref != actual.artifact_id
    assert receipt.model_binding.planned_model_artifact_ref == original_contract.model_artifact_ref
    assert receipt.model_binding.actual_model_artifact_ref == actual.artifact_id
    assert receipt.model_binding.planned_output_contract_id == original_contract.contract_id
    assert receipt.training_preview.model_output_contract.model_artifact_ref == actual.artifact_id
    assert (
        receipt.training_preview.model_output_contract.contract_id != original_contract.contract_id
    )
    assert receipt.training_preview.prediction_evaluation == evaluation
    assert (
        receipt.training_preview.group_columns
        == preparation.input_preview.dataset_snapshot.group_columns
    )
    assert receipt.training_preview.metric_results == evaluation.metric_results
    assert receipt.training_preview.training_run_permitted is False
    assert receipt.training_preview.model_registry_write_permitted is False
    package = receipt.registry_package
    assert package.model_artifact.artifact_id == actual.artifact_id
    assert package.model_artifact.content_hash == actual.sha256
    assert package.model_artifact.byte_size == actual.byte_size
    assert package.model_artifact.metadata["model_binding"] == receipt.model_binding.model_dump(
        mode="json"
    )
    assert (
        package.training_config.hyperparameters == spec.training_request.manifest.request.parameters
    )
    assert package.training_config.random_seed == preparation.resource_profile.random_seed
    assert package.training_config.training_preview_ref == receipt.training_preview.preview_id
    assert (
        package.dataset_reference.dataset_snapshot_ref
        == evaluation.request.dataset_snapshot.dataset_id
    )
    assert {
        m.metric_name: m.observed_value for m in package.metric_references
    } == evaluation.metric_results
    assert all(m.split_name == "validation" for m in package.metric_references)
    assert package.evidence_level is EvidenceLevel.DRY_RUN
    assert package.qualification_ceiling is ClaimEligibility.ENGINEERING_VALIDATION
    assert package.registry_write_permitted is package.promotion_permitted is False
    assert receipt.model_execution_verified is receipt.registry_write_performed is False
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    candidate_request, _ = _candidate_request(tmp_path, receipt)
    candidate = CANDIDATES["import_candidates"](candidate_request)
    ranking_request = _ranking(receipt, candidate)
    ranking = ml.build_ml_active_learning_bridge(ranking_request)
    assert ranking.active_learning_rank_ready is True
    assert ranking.ranked_candidate_refs == ["new.candidate.1", "new.candidate.0"]
    assert len(ranking.campaign_task_proposals) == 2
    assert ranking.registry_promotion_permitted is False
    for proposal in ranking.campaign_task_proposals:
        assert proposal.prediction_provenance.model_artifact_ref == actual.artifact_id
        assert proposal.side_effect_performed is False
    restored = ml.MlRandomForestHandoffReceipt.model_validate_json(receipt.model_dump_json())
    assert (
        ml.validate_ml_random_forest_handoff_receipt(
            restored, artifact_store=LocalArtifactStoreAdapter(store.profile)
        )
        == receipt
    )
    assert (
        ml.build_ml_active_learning_bridge(
            ml.MlActiveLearningBridgeRequest.model_validate_json(ranking_request.model_dump_json())
        )
        == ranking
    )
    assert calls[call_count:] == []


def _edit(value, path, replacement):
    """Exercise native model_copy drift, including nested mutable dictionaries."""
    if not path:
        return replacement
    first, *rest = path
    if isinstance(value, dict):
        return {**value, first: _edit(value[first], rest, replacement)}
    if isinstance(value, (tuple, list)):
        result = list(value)
        result[first] = _edit(result[first], rest, replacement)
        return tuple(result) if isinstance(value, tuple) else result
    return value.model_copy(update={first: _edit(getattr(value, first), rest, replacement)})


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        (("model_binding", "archive_sha256"), "0" * 64),
        (("model_binding", "planned_output_contract_id"), "other"),
        (("model_binding", "planned_model_artifact_ref"), "other"),
        (("model_binding", "resolved_output_contract_id"), "other"),
        (("model_binding", "actual_model_artifact_ref"), "other"),
        (("registry_package", "package_id"), "other"),
        (("registry_package", "model_artifact", "artifact_id"), "other"),
        (("registry_package", "model_artifact", "content_hash"), "0" * 64),
        (("registry_package", "model_artifact", "storage_ref"), "other"),
        (("registry_package", "model_artifact", "byte_size"), 1),
        (("registry_package", "model_artifact", "metadata", "training_run_id"), "other"),
        (("registry_package", "model_artifact", "metadata", "model_execution_verified"), True),
        (("registry_package", "feature_schema", "feature_columns"), ("other",)),
        (("registry_package", "feature_schema", "feature_recipe_ref"), "other"),
        (("registry_package", "feature_schema", "feature_dtypes"), {"feature": "invented"}),
        (("registry_package", "training_config", "hyperparameters", "random_state"), 1001),
        (("registry_package", "training_config", "random_seed"), 1001),
        (("registry_package", "training_config", "training_preview_ref"), "other"),
        (("registry_package", "training_config", "stop_condition_refs"), ("other",)),
        (("registry_package", "dataset_reference", "dataset_snapshot_ref"), "other"),
        (("registry_package", "dataset_reference", "schema_hash"), "0" * 64),
        (("registry_package", "dataset_reference", "row_order_hash"), "0" * 64),
        (("registry_package", "dataset_reference", "split_row_counts", "train"), 100),
        (("registry_package", "dataset_reference", "leakage_check_refs"), ("other",)),
        (("registry_package", "metric_references", 0, "observed_value"), 100.0),
        (("registry_package", "metric_references", 0, "source_refs"), ("other",)),
        (("registry_package", "metric_references", 0, "split_name"), "test"),
        (("registry_package", "storage_references", 0, "storage_location"), "file:///other"),
        (("registry_package", "storage_references", 1, "content_hashes"), ("0" * 64,)),
        (("registry_package", "promotion_permitted"), True),
        (("registry_package", "registry_write_permitted"), True),
        (("training_preview", "model_output_contract", "model_artifact_ref"), "other"),
        (("training_preview", "group_columns"), ("other",)),
        (("training_preview", "determinism_key"), "0" * 64),
        (("training_preview", "source_refs"), ["other"]),
        (("request", "request_id"), "another.handoff"),
        (("model_execution_verified",), True),
        (("registry_write_performed",), True),
    ],
)
def test_rehashed_mapping_or_derived_records_cannot_replace_original(
    handoff_case, path, replacement
):
    receipt = _edit(_compile(handoff_case), path, replacement)
    payload = receipt.model_dump(mode="json", exclude={"receipt_sha256"})
    digest = sha256(
        json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
    ).hexdigest()
    receipt = receipt.model_copy(update={"receipt_sha256": digest})
    with pytest.raises(ValueError):
        ml.validate_ml_random_forest_handoff_receipt(receipt, artifact_store=handoff_case[1][3])


@pytest.mark.parametrize("value", [True, float("nan"), float("inf"), False])
@pytest.mark.parametrize("mode", ["request", "receipt"])
def test_native_metric_types_cannot_be_normalized_away(handoff_case, value, mode):
    if mode == "request":
        obj = _edit(
            handoff_case[0], ("validation_receipt", "evaluation", "metric_results", "mae"), value
        )
        with pytest.raises(ValueError):
            ml.compile_ml_random_forest_handoff(obj, artifact_store=handoff_case[1][3])
    else:
        obj = _edit(
            _compile(handoff_case),
            ("registry_package", "metric_references", 0, "observed_value"),
            value,
        )
        with pytest.raises(ValueError):
            ml.validate_ml_random_forest_handoff_receipt(obj, artifact_store=handoff_case[1][3])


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
def test_copied_invalid_budget_prevents_store_reads(handoff_case, field):
    request = _edit(handoff_case[0], ("validation_receipt", "request", field), True)
    probe = HELPERS["ReadProbe"](handoff_case[1][3])
    with pytest.raises(ValueError):
        ml.compile_ml_random_forest_handoff(request, artifact_store=probe)
    assert probe.calls == []


@pytest.mark.parametrize("reference", ["", " ", " untrimmed"])
def test_invalid_handoff_id_prevents_store_reads(handoff_case, reference):
    probe = HELPERS["ReadProbe"](handoff_case[1][3])
    with pytest.raises(ValueError):
        ml.compile_ml_random_forest_handoff(
            handoff_case[0].model_copy(update={"request_id": reference}), artifact_store=probe
        )
    assert probe.calls == []


@pytest.mark.parametrize("role", ["ml_training_archive", "model", "raw_output"])
def test_failed_store_read_propagates_without_retry_or_write(handoff_case, role):
    request, case = handoff_case
    probe = HELPERS["ReadProbe"](case[3], role=role, failure=OSError("synthetic read failure"))
    with pytest.raises(OSError, match="synthetic read failure"):
        ml.compile_ml_random_forest_handoff(request, artifact_store=probe)
    assert len(probe.calls) == {"ml_training_archive": 1, "model": 2, "raw_output": 3}[role]
    assert _compile(handoff_case).registry_write_performed is False


@pytest.mark.parametrize("target", ["source", "model", "prediction", "archive"])
def test_replay_rechecks_original_bytes_and_can_resume_after_restoration(handoff_case, target):
    receipt = _compile(handoff_case)
    evaluation = receipt.request.validation_receipt.evaluation
    if target == "source":
        path = Path(evaluation.request.dataset_snapshot.source_hashes[0].source_path)
    elif target == "archive":
        request = receipt.request.validation_receipt.request.archive_request
        path = Path(handoff_case[1][3].read(request).object_uri.removeprefix("file://"))
    else:
        artifact = (
            evaluation.request.model_artifact
            if target == "model"
            else evaluation.request.prediction_artifact
        )
        path = Path(artifact.uri.removeprefix("file://"))
    before = path.read_bytes()
    path.write_bytes(b"synthetic drift")
    try:
        with pytest.raises((ValueError, OSError, ArtifactStoreIntegrityError)):
            ml.validate_ml_random_forest_handoff_receipt(receipt, artifact_store=handoff_case[1][3])
    finally:
        path.write_bytes(before)
    assert (
        ml.validate_ml_random_forest_handoff_receipt(receipt, artifact_store=handoff_case[1][3])
        == receipt
    )


def test_planned_model_identity_cannot_be_used_for_actual_candidate_results(handoff_case, tmp_path):
    receipt = _compile(handoff_case)
    request, payload = _candidate_request(tmp_path, receipt)
    payload["model_artifact_ref"] = receipt.model_binding.planned_model_artifact_ref
    CANDIDATES["rewrite_candidates"](request, payload, tmp_path)
    with pytest.raises(ValueError):
        CANDIDATES["import_candidates"](request)


def test_old_preparation_cannot_silently_accept_actual_evaluation(handoff_case):
    request, case = handoff_case
    prep = case[5].training_request.manifest.request.training_preparation
    with pytest.raises(ValueError, match="evaluation does not match"):
        ml.MlTrainingEvaluationPreviewRequest.model_validate(
            {
                **prep.model_dump(),
                "metric_results": request.validation_receipt.evaluation.metric_results,
                "prediction_evaluation": request.validation_receipt.evaluation,
            }
        )


def test_original_metric_targets_and_directions_are_preserved(tmp_path, monkeypatch, request):
    original_compile = ml.compile_ml_training_manifest

    def with_explicit_targets(manifest_request):
        prep = manifest_request.training_preparation
        if prep.metrics == ["mae", "rmse"]:
            prep = prep.model_copy(
                update={
                    "metric_directions": {"mae": "lower_is_better", "rmse": "lower_is_better"},
                    "benchmark_metric_targets": {"mae": 0.3, "rmse": 0.2},
                }
            )
            manifest_request = manifest_request.model_copy(update={"training_preparation": prep})
        return original_compile(manifest_request)

    monkeypatch.setattr(ml, "compile_ml_training_manifest", with_explicit_targets)
    case = handoff_case.__wrapped__(tmp_path, monkeypatch, request)
    receipt = _compile(case)
    assert receipt.training_preview.benchmark_metric_targets == {"mae": 0.3, "rmse": 0.2}
    assert [
        (item.metric_name, item.target_value, item.direction, item.meets_target)
        for item in receipt.registry_package.metric_references
    ] == [
        ("mae", 0.3, "lower_is_better", True),
        ("rmse", 0.2, "lower_is_better", False),
    ]


@pytest.mark.parametrize("change", ["extra", "version", "digest", "flag_zero"])
def test_receipt_contract_and_digest_are_not_optional(handoff_case, change):
    receipt = _compile(handoff_case)
    if change == "extra":
        payload = receipt.model_dump(mode="json")
        payload["inference_permitted"] = True
        with pytest.raises(ValueError):
            ml.MlRandomForestHandoffReceipt.model_validate_json(json.dumps(payload))
    else:
        values = {
            "version": {"contract_version": "future.v2"},
            "digest": {"receipt_sha256": "0" * 64},
            "flag_zero": {"registry_write_performed": 0},
        }[change]
        with pytest.raises(ValueError):
            ml.validate_ml_random_forest_handoff_receipt(
                receipt.model_copy(update=values), artifact_store=handoff_case[1][3]
            )


def test_new_process_recovers_handoff_and_ranking_without_model_imports(handoff_case, tmp_path):
    receipt = _compile(handoff_case)
    candidate_request, _ = _candidate_request(tmp_path, receipt)
    candidate = CANDIDATES["import_candidates"](candidate_request)
    ranking_request = _ranking(receipt, candidate)
    receipt_path = tmp_path / "handoff.json"
    ranking_path = tmp_path / "ranking.json"
    receipt_path.write_text(receipt.model_dump_json())
    ranking_path.write_text(ranking_request.model_dump_json())
    script = tmp_path / "replay_handoff.py"
    script.write_text("""
import importlib.abc, sys
from pathlib import Path
class RejectModelImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'skops', 'sklearn'}: raise AssertionError('model import forbidden')
sys.meta_path.insert(0, RejectModelImports())
import chem_compute_ml as ml
from chem_compute_ops import LocalArtifactStoreAdapter
receipt = ml.MlRandomForestHandoffReceipt.model_validate_json(Path(sys.argv[1]).read_bytes())
store = LocalArtifactStoreAdapter(receipt.request.validation_receipt.request.archive_request.profile)
assert ml.validate_ml_random_forest_handoff_receipt(receipt, artifact_store=store) == receipt
request = ml.MlActiveLearningBridgeRequest.model_validate_json(Path(sys.argv[2]).read_bytes())
assert request.training_preview == receipt.training_preview
ranking = ml.build_ml_active_learning_bridge(request)
assert ranking.ranked_candidate_refs == ['new.candidate.1', 'new.candidate.0']
assert ranking.registry_promotion_permitted is False
assert all(p.prediction_provenance.model_artifact_ref == receipt.model_binding.actual_model_artifact_ref for p in ranking.campaign_task_proposals)
print(receipt.receipt_sha256)
""")
    result = subprocess.run(
        [sys.executable, str(script), str(receipt_path), str(ranking_path)],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == receipt.receipt_sha256
