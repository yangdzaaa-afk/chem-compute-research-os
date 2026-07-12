from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from chem_compute_core.contracts import FailureRecord, GateStatus

import chem_compute_ml as ml

DATASET_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "ml" / "minimal_dataset_snapshot.csv"
)
BENCHMARK_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "ml_screening_metrics.json"


def _benchmark_payload() -> dict[str, Any]:
    return json.loads(BENCHMARK_FIXTURE_PATH.read_text(encoding="utf-8"))


def _dataset_snapshot() -> ml.DatasetSnapshot:
    return ml.freeze_dataset_snapshot(
        ml.DatasetFreezeRequest(
            dataset_id="dataset.ml.screen.fixture",
            source_path=str(DATASET_FIXTURE_PATH),
            source_refs=("source.ml.fixture",),
            split_strategy=ml.SplitStrategySpec(
                strategy_id="split.ml.screen.fixture.fixed.v1",
                strategy="fixed_column",
                split_column="split",
                method_profile_ref="method.ml.split.fixed_column.fixture.v1",
                source_refs=("source.ml.fixture",),
            ),
            feature_recipe=ml.FeatureRecipeSpec(
                recipe_id="feature.ml.screen.fixture.scalar.v1",
                feature_columns=("feature",),
                target_column="target",
                method_profile_ref="method.ml.feature.scalar.fixture.v1",
                source_refs=("source.ml.fixture",),
            ),
        )
    )


def _input_preview() -> ml.MlInputObjectPreview:
    return ml.prepare_ml_input_object_preview(
        ml.MlInputObjectPreviewRequest(
            request_id="ml-input.screen.fixture",
            research_decision_package_ref="rdp.ml.screen.fixture",
            research_question_ref="rq.ml.screen.fixture",
            task_graph_ref="task-graph.ml.fixture",
            task_family_decision="active_learning",
            dataset_snapshot=_dataset_snapshot(),
            target_spec={
                "column": "target",
                "unit": "eV",
                "optimization_direction": "minimize",
            },
            feature_spec={
                "feature_family": "scalar_fixture",
                "columns": ["feature"],
            },
            split_spec={
                "strategy": "fixed_column",
                "split_refs": _dataset_snapshot().split_refs,
            },
            benchmark_suite_ref="benchmark-suite.ml.fixture",
            source_refs=["DESIGN-DOC-0075", "PLAN-B011"],
        )
    )


def _training_preview() -> ml.MlTrainingEvaluationPreview:
    return ml.compile_ml_training_evaluation_preview(
        ml.MlTrainingEvaluationPreviewRequest(
            request_id="ml-train.screen.fixture",
            input_preview=_input_preview(),
            model_family="random_forest_baseline",
            training_profile_ref="training-profile.ml.fixture",
            metrics=["mae_ev", "r2"],
            benchmark_metric_targets={"mae_ev": 0.25},
            source_refs=["DESIGN-DOC-0076", "PLAN-B011"],
        )
    )


def test_ml_input_preview_keeps_dataset_local_and_not_modeling_success() -> None:
    preview = _input_preview()
    dumped = preview.model_dump(mode="json")

    assert isinstance(preview, ml.MlInputObjectPreview)
    assert preview.preview_id == "ml-input.screen.fixture.preview"
    assert preview.task_family == "active_learning"
    assert preview.dataset_ref == "dataset.ml.screen.fixture"
    assert preview.planned_input_roles == [
        "research_question",
        "dataset_snapshot",
        "target_spec",
        "feature_spec",
        "split_spec",
        "benchmark_suite",
    ]
    assert preview.dataset_validated is True
    assert preview.input_object_ready is True
    assert preview.modeling_success is False
    assert preview.training_or_evaluation_executed is False
    assert preview.registry_promotion_permitted is False
    assert preview.evidence_level == "dry_run"
    assert preview.qualification_ceiling == "fixture_validated_only"
    assert "run_handle" not in dumped
    assert "scientific_conclusion" not in dumped
    assert "accepted_claim" not in dumped


def test_ml_training_evaluation_preview_blocks_execution_and_registry_promotion() -> None:
    preview = _training_preview()
    dumped = preview.model_dump(mode="json")

    assert isinstance(preview, ml.MlTrainingEvaluationPreview)
    assert preview.preview_id == "ml-train.screen.fixture.preview"
    assert preview.feature_built is True
    assert preview.split_locked is True
    assert preview.training_profile_ready is True
    assert preview.benchmark_completed is False
    assert preview.training_run_permitted is False
    assert preview.benchmark_execution_permitted is False
    assert preview.model_registry_write_permitted is False
    assert preview.expected_artifact_roles == [
        "dataset_snapshot",
        "feature_preview",
        "split_manifest",
        "training_profile",
        "benchmark_summary",
    ]
    assert preview.command_preview == [
        "blocked: ML training preview for ml-train.screen.fixture",
        "blocked: no training run without execution authorization",
        "blocked: no registry write without benchmark and review gates",
    ]
    assert "external_id" not in dumped
    assert "run_handle" not in dumped


def test_ml_active_learning_analysis_and_recovery_stay_proposal_only() -> None:
    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest(
            request_id="ml-active.screen.fixture",
            training_preview=_training_preview(),
            candidate_pool_ref="candidate-pool.ml.fixture",
            benchmark_payload=_benchmark_payload(),
            acquisition_function="expected_improvement",
            top_k=2,
            source_refs=["DESIGN-DOC-0077", "PLAN-B011"],
        )
    )
    analysis = ml.analyze_ml_benchmark_preview(bridge)
    recovery = ml.classify_ml_failure(
        FailureRecord(
            run_id="run.fixture.ml.screen",
            failure_type="benchmark_degraded",
            message="Fixture benchmark is not enough for model promotion.",
            evidence_refs=[bridge.bridge_quality_gate.gate_id],
        )
    )

    assert isinstance(bridge, ml.MlActiveLearningBridge)
    assert bridge.active_learning_rank_ready is True
    assert bridge.registry_candidate is True
    assert bridge.registry_promotion_permitted is False
    assert bridge.external_evaluation_request_preview_ready is True
    assert bridge.external_evaluation_requested is False
    assert bridge.external_evaluation_collected is False
    assert bridge.ranked_candidate_refs == ["candidate.cat-001", "candidate.cat-002"]
    assert bridge.evidence_record.level == "model_prediction"
    assert bridge.claim_eligibility_ceiling == "internal_review"
    assert bridge.rejected_scientific_claims == [
        "accepted_model_claim",
        "production_model_registration",
        "published_scientific_conclusion",
    ]

    assert analysis.summary["claim_eligibility_ceiling"] == "internal_review"
    assert analysis.summary["best_candidate_ref"] == "candidate.cat-001"
    assert analysis.gate_results[0].status == GateStatus.BLOCKED
    assert "external_evaluation_required" in analysis.gate_results[0].blockers
    assert "artifact_evidence_binding_required" in analysis.gate_results[0].blockers
    assert "accepted_claim_release_blocked" in analysis.gate_results[0].blockers

    assert recovery.recoverable is True
    assert recovery.strategy == "ml_recovery_review_required"
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED
    assert "return_to_benchmark_or_feature_review" in recovery.actions
