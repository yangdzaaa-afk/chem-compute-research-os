from __future__ import annotations

from chem_compute_core.contracts import (
    FailureRecord,
    GateResult,
    GateStatus,
    RecoveryPlan,
    Severity,
)


def classify_ml_failure(failure: FailureRecord) -> RecoveryPlan:
    failure_type = failure.failure_type.casefold()
    if "drift" in failure_type or "leakage" in failure_type:
        return RecoveryPlan(
            recoverable=False,
            strategy="ml_dataset_drift_or_leakage_blocked",
            actions=[
                "freeze_dataset_and_feature_contract",
                "return_to_dataset_holdout_and_leakage_review",
                "record_negative_or_inconclusive_ml_result",
            ],
            gate_result=_blocked_gate(
                failure,
                blockers=[
                    "dataset_drift_review_required",
                    "external_holdout_or_leakage_review_required",
                    "claim_release_blocked",
                ],
                message=(
                    "ML dataset drift or leakage blocks recovery until holdout review."
                ),
            ),
        )
    if _is_bad_metric_failure(failure_type):
        return RecoveryPlan(
            recoverable=False,
            strategy="ml_metric_rejection_or_benchmark_review_required",
            actions=[
                "record_negative_or_inconclusive_ml_result",
                "return_to_benchmark_or_feature_review",
                "keep_model_registry_promotion_blocked",
            ],
            gate_result=_blocked_gate(
                failure,
                blockers=[
                    "metric_target_not_met",
                    "benchmark_or_feature_review_required",
                    "claim_release_blocked",
                ],
                message=(
                    "ML metric failure blocks retry-based success and requires "
                    "benchmark review."
                ),
            ),
        )
    if _is_training_runtime_failure(failure_type):
        return _recovery_review_plan(
            failure,
            strategy="ml_training_retry_preparation_required",
            blockers=[
                "training_artifact_or_checkpoint_review_required",
                "resource_budget_review_required",
                "authorization_required_before_training_retry",
            ],
            actions=[
                "inspect_training_logs_and_resource_profile",
                "verify_training_artifacts_or_checkpoint",
                "retry_training_only_after_authorization",
            ],
            message="ML training retry requires artifact, resource, and authorization review.",
        )
    if (
        "benchmark" in failure_type
        or "feature" in failure_type
    ):
        return _recovery_review_plan(
            failure,
            strategy="ml_benchmark_or_feature_review_required",
            blockers=[
                "benchmark_or_feature_review_required",
                "claim_release_blocked",
            ],
            actions=[
                "return_to_benchmark_or_feature_review",
                "downgrade_to_proposal_only",
                "rerun_training_only_after_authorization",
            ],
        )
    if "registry" in failure_type or "promotion" in failure_type:
        return _recovery_review_plan(
            failure,
            strategy="ml_registry_metadata_review_required",
            blockers=["registry_metadata_review_required"],
            actions=[
                "freeze_registry_candidate",
                "bind_benchmark_and_external_evaluation_evidence",
            ],
        )
    if "external" in failure_type or "evaluation" in failure_type:
        return _recovery_review_plan(
            failure,
            strategy="ml_external_evaluation_recollection_required",
            blockers=[
                "external_evaluation_trace_required",
                "accepted_claim_release_blocked",
            ],
            actions=[
                "return_to_external_evaluation_bridge_review",
                "collect_evaluation_artifacts_before_claim_review",
            ],
            message="ML external evaluation recovery requires traceable artifacts.",
        )
    return RecoveryPlan(
        recoverable=False,
        strategy="ml_terminal_review_required",
        actions=["route_failure_to_operator_review"],
        gate_result=_blocked_gate(
            failure,
            blockers=["unclassified_ml_failure"],
            message="ML failure requires operator classification before recovery.",
        ),
    )


def _recovery_review_plan(
    failure: FailureRecord,
    *,
    strategy: str = "ml_recovery_review_required",
    blockers: list[str],
    actions: list[str],
    message: str = "ML recovery requires review before any retry or side effect.",
) -> RecoveryPlan:
    return RecoveryPlan(
        recoverable=True,
        strategy=strategy,
        actions=actions,
        gate_result=_blocked_gate(
            failure,
            blockers=blockers,
            message=message,
        ),
    )


def _is_training_runtime_failure(failure_type: str) -> bool:
    return any(
        token in failure_type
        for token in (
            "training",
            "train",
            "timeout",
            "walltime",
            "out_of_memory",
            "oom",
            "resource",
            "worker",
            "checkpoint",
            "runtime",
        )
    )


def _is_bad_metric_failure(failure_type: str) -> bool:
    return any(
        token in failure_type
        for token in (
            "metric",
            "mae",
            "rmse",
            "accuracy",
            "auc",
            "score",
            "quality",
            "target_failed",
        )
    )


def _blocked_gate(
    failure: FailureRecord,
    *,
    blockers: list[str],
    message: str,
) -> GateResult:
    return GateResult(
        gate_id=f"ml.recovery.{failure.run_id}",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message=message,
        evidence_refs=list(failure.evidence_refs),
        blockers=blockers,
        recommendations=[
            "do not mark the model successful",
            "do not promote registry candidates from recovery planning",
        ],
    )
