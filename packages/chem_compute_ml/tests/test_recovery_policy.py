from __future__ import annotations

from chem_compute_core.contracts import FailureRecord, GateStatus

from chem_compute_ml import classify_ml_failure


def _failure(failure_type: str) -> FailureRecord:
    return FailureRecord(
        run_id=f"run.fixture.ml.{failure_type}",
        failure_type=failure_type,
        message=f"fixture ML failure: {failure_type}",
        evidence_refs=["evidence.fixture.ml"],
    )


def _blockers(failure_type: str) -> list[str]:
    plan = classify_ml_failure(_failure(failure_type))
    assert plan.gate_result is not None
    return list(plan.gate_result.blockers)


def test_ml_recovery_classifies_training_runtime_failure_as_retry_preparation() -> None:
    plan = classify_ml_failure(_failure("training_timeout"))

    assert plan.recoverable is True
    assert plan.strategy == "ml_training_retry_preparation_required"
    assert "inspect_training_logs_and_resource_profile" in plan.actions
    assert "retry_training_only_after_authorization" in plan.actions
    assert "resource_budget_review_required" in _blockers("training_timeout")
    assert "authorization_required_before_training_retry" in _blockers(
        "training_timeout"
    )
    assert plan.gate_result is not None
    assert plan.gate_result.status == GateStatus.BLOCKED


def test_ml_recovery_classifies_external_evaluation_failure_as_recollection() -> None:
    plan = classify_ml_failure(_failure("external_evaluation_artifact_missing"))

    assert plan.recoverable is True
    assert plan.strategy == "ml_external_evaluation_recollection_required"
    assert "return_to_external_evaluation_bridge_review" in plan.actions
    assert "collect_evaluation_artifacts_before_claim_review" in plan.actions
    assert "external_evaluation_trace_required" in _blockers(
        "external_evaluation_artifact_missing"
    )
    assert "accepted_claim_release_blocked" in _blockers(
        "external_evaluation_artifact_missing"
    )


def test_ml_recovery_rejects_bad_metrics_without_retrying_training() -> None:
    plan = classify_ml_failure(_failure("metric_target_failed"))

    assert plan.recoverable is False
    assert plan.strategy == "ml_metric_rejection_or_benchmark_review_required"
    assert "record_negative_or_inconclusive_ml_result" in plan.actions
    assert "return_to_benchmark_or_feature_review" in plan.actions
    assert "authorization_required_before_training_retry" not in _blockers(
        "metric_target_failed"
    )
    assert "metric_target_not_met" in _blockers("metric_target_failed")


def test_ml_recovery_rejects_dataset_drift_until_holdout_review() -> None:
    plan = classify_ml_failure(_failure("dataset_drift_detected"))

    assert plan.recoverable is False
    assert plan.strategy == "ml_dataset_drift_or_leakage_blocked"
    assert "freeze_dataset_and_feature_contract" in plan.actions
    assert "record_negative_or_inconclusive_ml_result" in plan.actions
    assert "dataset_drift_review_required" in _blockers("dataset_drift_detected")
    assert "external_holdout_or_leakage_review_required" in _blockers(
        "dataset_drift_detected"
    )


def test_ml_recovery_routes_unknown_failures_to_operator_review() -> None:
    plan = classify_ml_failure(_failure("unexpected_fixture_failure"))

    assert plan.recoverable is False
    assert plan.strategy == "ml_terminal_review_required"
    assert "unclassified_ml_failure" in _blockers("unexpected_fixture_failure")
