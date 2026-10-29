"""Daily preparation consumes the same frozen data without inventing governance."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from chem_compute_core.contracts import GateStatus
from chem_compute_core.execution_mode import ExecutionMode
from chem_compute_ml.input_objects import decision_bound_manifest_for_preview

import chem_compute_ml as ml


def daily_input_payload(tmp_path: Path, mode: str = "assist") -> dict:
    path = tmp_path / "daily.csv"
    path.write_text(
        "structure_group,reaction_group,feature,target,split\n"
        "s1,r1,1,2,train\ns2,r2,2,3,train\n"
        "s3,r3,3,4,validation\ns4,r4,4,5,test\n",
        encoding="utf-8",
    )
    snapshot = ml.freeze_dataset_snapshot(
        ml.DatasetFreezeRequest(
            dataset_id="dataset.daily",
            source_path=str(path),
            source_refs=("source.synthetic",),
            split_strategy=ml.SplitStrategySpec(
                strategy_id="split.daily",
                strategy="fixed_column",
                split_column="split",
                group_columns=("structure_group", "reaction_group"),
                method_profile_ref="method.split.fixture",
                source_refs=("source.split",),
            ),
            feature_recipe=ml.FeatureRecipeSpec(
                recipe_id="recipe.daily",
                feature_columns=("feature",),
                target_column="target",
                method_profile_ref="method.features.fixture",
                source_refs=("source.features",),
            ),
        )
    )
    return {
        "request_id": "prepare.daily",
        "execution_mode": mode,
        "task_family_decision": "active_learning",
        "method_profile_ref": "method.ml.fixture",
        "method_profile_sha256": "a" * 64,
        "dataset_snapshot": snapshot.model_dump(mode="json"),
        "target_spec": {"column": "target"},
        "feature_spec": {"columns": ["feature"]},
        "split_spec": snapshot.split_spec,
        "benchmark_suite_ref": "benchmark.fixture",
        "source_refs": ["source.synthetic"],
    }


def prepare_daily(payload: dict) -> ml.MlInputObjectPreview:
    return ml.prepare_ml_input_object_preview(
        ml.MlInputObjectPreviewRequest.model_validate_json(json.dumps(payload))
    )


def training_payload(preview: ml.MlInputObjectPreview) -> dict:
    return {
        "request_id": "training.daily",
        "input_preview": preview.model_dump(mode="json"),
        "model_family": "random_forest",
        "training_profile_ref": "training.fixture",
        "metrics": ["mae_ev"],
        "metric_results": {"mae_ev": 0.2},
        "metric_directions": {"mae_ev": "lower_is_better"},
        "benchmark_metric_targets": {"mae_ev": 0.25},
        "resource_profile": {
            "profile_id": "budget.fixture",
            "runner_kind": "local_small_run",
            "cpu_cores": 1,
            "memory_gb": 1.0,
            "max_walltime_minutes": 5,
            "max_train_rows": 2,
            "max_validation_rows": 1,
            "random_seed": 17,
        },
        "stop_conditions": [
            {
                "condition_id": "stop.fixture",
                "kind": "walltime_limit",
                "max_walltime_minutes": 5,
                "reason": "synthetic preview budget",
            }
        ],
        "model_output_contract": {
            "contract_id": "output.fixture",
            "model_artifact_ref": "model.preview.fixture",
            "prediction_schema": {"prediction": "float", "uncertainty": "float"},
            "target_column": "target",
            "feature_columns": ["feature"],
            "serialization_format": "json",
        },
        "source_refs": ["metrics.synthetic"],
    }


def compile_daily(payload: dict) -> ml.MlTrainingEvaluationPreview:
    return ml.compile_ml_training_evaluation_preview(
        ml.MlTrainingEvaluationPreviewRequest.model_validate_json(json.dumps(payload))
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_input_and_training_preview_without_governance(tmp_path, mode):
    payload = daily_input_payload(tmp_path, mode)
    before = (tmp_path / "daily.csv").read_bytes()
    preview = prepare_daily(payload)
    assert preview.execution_mode == mode
    assert preview.input_object_ready
    assert preview.research_decision_package_ref is None
    assert preview.task_graph_ref is None
    assert preview.method_decision_ref is None
    assert preview.modeling_decision_ref is None
    assert preview.parameter_decision_set_refs == []
    assert preview.canonical_object_ref is None
    assert preview.coordinate_set_ref is None
    assert preview.decision_bound_input_manifest is None
    assert "research_question" not in preview.planned_input_roles
    restored = ml.MlInputObjectPreview.model_validate_json(preview.model_dump_json())
    assert restored == preview
    training = compile_daily(training_payload(restored))
    assert training.execution_mode == mode
    assert training.research_decision_package_ref is None
    assert training.task_graph_ref is None
    assert training.group_columns == ("structure_group", "reaction_group")
    assert training.training_run_permitted is False
    assert training.benchmark_completed is False
    assert training.qualification_ceiling == "fixture_validated_only"
    assert "fixture" in training.metric_evidence_record.limitations[0]
    assert (
        ml.MlTrainingEvaluationPreview.model_validate_json(training.model_dump_json()) == training
    )
    assert compile_daily(training_payload(restored)).determinism_key == training.determinism_key
    assert list(tmp_path.iterdir()) == [tmp_path / "daily.csv"]
    assert (tmp_path / "daily.csv").read_bytes() == before


def test_missing_mode_keeps_existing_controlled_request_boundary(tmp_path):
    payload = daily_input_payload(tmp_path)
    payload.pop("execution_mode")
    with pytest.raises(ValueError, match="decision_context"):
        prepare_daily(payload)


@pytest.mark.parametrize(
    "field", ["research_decision_package_ref", "task_graph_ref", "method_decision_ref"]
)
def test_daily_mode_does_not_silently_accept_controlled_references(tmp_path, field):
    payload = daily_input_payload(tmp_path)
    payload[field] = "unverified.research.reference"
    with pytest.raises(ValueError, match=r"daily.*decision|daily.*controlled"):
        prepare_daily(payload)


def test_daily_preview_cannot_be_cast_to_controlled_input_or_manifest(tmp_path):
    request = ml.MlInputObjectPreviewRequest.model_validate_json(
        json.dumps(daily_input_payload(tmp_path))
    )
    with pytest.raises(ValueError, match="decision_context"):
        ml.prepare_ml_input_object_preview(
            request.model_copy(update={"execution_mode": ExecutionMode.CONTROLLED})
        )
    preview = ml.prepare_ml_input_object_preview(request)
    with pytest.raises(ValueError, match=r"controlled|manifest"):
        decision_bound_manifest_for_preview(preview)
    forged = preview.model_copy(update={"execution_mode": ExecutionMode.CONTROLLED})
    with pytest.raises(ValueError, match=r"controlled|decision"):
        compile_daily(training_payload(forged))
    gate = ml.validate_ml_final_input_approval(preview, None)
    assert gate.status is GateStatus.FAIL


@pytest.mark.parametrize("drift", ["file", "groups", "target", "features", "split"])
def test_daily_preparation_revalidates_content_and_specs(tmp_path, drift):
    payload = daily_input_payload(tmp_path)
    if drift == "file":
        path = tmp_path / "daily.csv"
        path.write_text(path.read_text().replace("s4,r4", "s1,r4"))
    elif drift == "groups":
        payload["dataset_snapshot"]["group_columns"] = []
    elif drift == "target":
        payload["target_spec"]["column"] = "wrong"
    elif drift == "features":
        payload["feature_spec"]["columns"] = ["reaction_group"]
    else:
        payload["split_spec"].pop("group_columns")
    with pytest.raises(ValueError, match=r"split_leakage|snapshot|split_spec|target|feature"):
        prepare_daily(payload)


@pytest.mark.parametrize(
    "fault", ["train_rows", "validation_rows", "walltime", "missing_validation"]
)
def test_training_preview_refuses_conflicting_data_or_stop_budgets(tmp_path, fault):
    source = daily_input_payload(tmp_path)
    if fault in {"missing_validation", "validation_rows"}:
        path = tmp_path / "daily.csv"
        path.write_text(
            path.read_text().replace(",validation", ",test")
            if fault == "missing_validation"
            else path.read_text().replace("s2,r2,2,3,train", "s2,r2,2,3,validation")
        )
        old = ml.DatasetSnapshot.model_validate_json(json.dumps(source["dataset_snapshot"]))
        snap = ml.freeze_dataset_snapshot(
            ml.DatasetFreezeRequest(
                dataset_id=old.dataset_id,
                source_path=str(path),
                source_refs=old.source_refs,
                split_strategy=old.split_strategy,
                feature_recipe=old.feature_recipe,
            )
        )
        source["dataset_snapshot"] = snap.model_dump(mode="json")
        source["split_spec"] = snap.split_spec
    payload = training_payload(prepare_daily(source))
    if fault == "train_rows":
        payload["resource_profile"]["max_train_rows"] = 1
    elif fault == "walltime":
        payload["stop_conditions"][0]["max_walltime_minutes"] = 6
    with pytest.raises(ValueError, match=r"budget|snapshot|partition"):
        compile_daily(payload)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), True, 10**400])
@pytest.mark.parametrize("field", ["metric_results", "benchmark_metric_targets"])
def test_training_preview_rejects_invalid_numeric_metrics(tmp_path, field, value):
    payload = training_payload(prepare_daily(daily_input_payload(tmp_path)))
    payload[field]["mae_ev"] = value
    with pytest.raises(ValueError, match=r"finite|numeric"):
        compile_daily(payload)


def test_daily_determinism_binds_mode_and_explicit_method_profile(tmp_path):
    payload = daily_input_payload(tmp_path)
    first = compile_daily(training_payload(prepare_daily(payload))).determinism_key
    payload["execution_mode"] = "reproducible"
    assert compile_daily(training_payload(prepare_daily(payload))).determinism_key != first
    payload["execution_mode"] = "assist"
    payload["method_profile_sha256"] = "b" * 64
    assert compile_daily(training_payload(prepare_daily(payload))).determinism_key != first


def test_daily_training_preview_remains_consumable_by_existing_ranking_archive(tmp_path):
    from datetime import UTC, datetime

    from chem_compute_ops import SqliteDurableStateStore

    training = compile_daily(training_payload(prepare_daily(daily_input_payload(tmp_path))))
    request = ml.MlActiveLearningBridgeRequest(
        request_id="ranking.daily",
        training_preview=training,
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
                evidence_refs=(training.metric_evidence_record.evidence_id,),
                rationale="synthetic",
            ),
        ),
        top_k=2,
        source_refs=["predictions.synthetic"],
    )
    database = tmp_path / "rankings.sqlite"
    result = ml.persist_ml_active_learning_bridge(
        request,
        state_store=SqliteDurableStateStore(database_path=database),
        recorded_at=datetime.now(UTC),
    )
    assert (
        ml.read_ml_active_learning_bridge(
            "ranking.daily", state_store=SqliteDurableStateStore(database_path=database)
        )
        == result
    )


def test_compiler_revalidates_copied_requests(tmp_path):
    preview = prepare_daily(daily_input_payload(tmp_path))
    request = ml.MlTrainingEvaluationPreviewRequest.model_validate_json(
        json.dumps(training_payload(preview))
    )
    with pytest.raises(ValueError, match="finite numeric"):
        ml.compile_ml_training_evaluation_preview(
            request.model_copy(update={"metric_results": {"mae_ev": float("nan")}})
        )
    with pytest.raises(ValueError, match="unique"):
        ml.compile_ml_training_evaluation_preview(
            request.model_copy(update={"metrics": ["mae_ev", "mae_ev"]})
        )


@pytest.mark.parametrize("field", ["memory", "threshold"])
def test_preview_refuses_nonfinite_memory_or_stop_threshold(tmp_path, field):
    payload = training_payload(prepare_daily(daily_input_payload(tmp_path)))
    if field == "memory":
        payload["resource_profile"]["memory_gb"] = float("inf")
    else:
        payload["stop_conditions"][0]["threshold"] = float("nan")
    with pytest.raises(ValueError, match="finite numeric"):
        compile_daily(payload)
