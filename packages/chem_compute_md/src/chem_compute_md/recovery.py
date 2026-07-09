from __future__ import annotations

from chem_compute_core.contracts import (
    FailureRecord,
    GateResult,
    GateStatus,
    RecoveryPlan,
    Severity,
)


def classify_md_failure(failure: FailureRecord) -> RecoveryPlan:
    failure_type = failure.failure_type.casefold()
    if (
        "sampling" in failure_type
        or "trajectory" in failure_type
        or "statistics" in failure_type
    ):
        return _recovery_review_plan(
            failure,
            blockers=[
                "statistical_sampling_review_required",
                "authorization_required_before_retry",
            ],
            actions=[
                "increase_sampling_or_replicates_after_authorization",
                "review_analysis_window_and_pbc_handling",
                "rerun_only_after_authorization",
            ],
        )
    if "energy" in failure_type or "unstable" in failure_type:
        return _recovery_review_plan(
            failure,
            blockers=[
                "stability_review_required",
                "method_profile_review_required",
                "authorization_required_before_retry",
            ],
            actions=[
                "review_timestep_thermostat_barostat_before_retry",
                "extend_equilibration_after_authorization",
                "rerun_only_after_authorization",
            ],
        )
    if "topology" in failure_type or "parameter" in failure_type:
        return RecoveryPlan(
            recoverable=False,
            strategy="md_system_preparation_blocked",
            actions=["return_to_topology_or_force_field_review"],
            gate_result=_blocked_gate(
                failure,
                blockers=["topology_or_parameterization_review_required"],
                message="MD recovery is blocked by system preparation evidence.",
            ),
        )
    return RecoveryPlan(
        recoverable=False,
        strategy="md_terminal_review_required",
        actions=["route_failure_to_operator_review"],
        gate_result=_blocked_gate(
            failure,
            blockers=["unclassified_md_failure"],
            message="MD failure requires operator classification before recovery.",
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
        strategy="md_recovery_review_required",
        actions=actions,
        gate_result=_blocked_gate(
            failure,
            blockers=blockers,
            message="MD recovery requires review before any retry or side effect.",
        ),
    )


def _blocked_gate(
    failure: FailureRecord,
    *,
    blockers: list[str],
    message: str,
) -> GateResult:
    return GateResult(
        gate_id=f"md.recovery.{failure.run_id}",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message=message,
        evidence_refs=list(failure.evidence_refs),
        blockers=blockers,
        recommendations=[
            "do not mark the run successful",
            "do not claim scientific readiness from recovery planning",
        ],
    )
