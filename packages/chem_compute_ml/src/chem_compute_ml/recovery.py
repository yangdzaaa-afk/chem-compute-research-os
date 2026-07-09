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
    if (
        "benchmark" in failure_type
        or "drift" in failure_type
        or "feature" in failure_type
    ):
        return _recovery_review_plan(
            failure,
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
            blockers=["registry_metadata_review_required"],
            actions=[
                "freeze_registry_candidate",
                "bind_benchmark_and_external_evaluation_evidence",
            ],
        )
    if "external" in failure_type or "evaluation" in failure_type:
        return _recovery_review_plan(
            failure,
            blockers=["external_evaluation_trace_required"],
            actions=[
                "return_to_external_evaluation_bridge_review",
                "collect_evaluation_artifacts_before_claim_review",
            ],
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
    blockers: list[str],
    actions: list[str],
) -> RecoveryPlan:
    return RecoveryPlan(
        recoverable=True,
        strategy="ml_recovery_review_required",
        actions=actions,
        gate_result=_blocked_gate(
            failure,
            blockers=blockers,
            message="ML recovery requires review before any retry or side effect.",
        ),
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
