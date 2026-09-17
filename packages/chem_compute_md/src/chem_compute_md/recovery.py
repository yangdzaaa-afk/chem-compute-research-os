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
    if "missing" in failure_type and (
        "trajectory" in failure_type or "artifact" in failure_type
    ):
        return _recovery_review_plan(
            failure,
            strategy="md_artifact_recollection_required",
            blockers=[
                "trajectory_artifact_recollection_required",
                "authorization_required_before_recollection",
            ],
            actions=[
                "recollect_declared_trajectory_artifacts_after_authorization",
                "rerun_only_if_artifacts_are_unrecoverable_and_authorized",
            ],
            message="MD recovery requires artifact recollection review.",
        )
    if "backend" in failure_type or "runner" in failure_type or "launch" in failure_type:
        return _recovery_review_plan(
            failure,
            strategy="md_backend_retry_preparation_required",
            blockers=[
                "backend_environment_review_required",
                "runner_resource_review_required",
                "authorization_required_before_retry",
            ],
            actions=[
                "review_backend_logs_and_runner_profile",
                "verify_resource_envelope_before_retry",
                "retry_backend_package_only_after_authorization",
            ],
            message="MD backend recovery requires runner and resource review.",
        )
    if "analysis" in failure_type or "unit" in failure_type or "parser" in failure_type:
        return RecoveryPlan(
            recoverable=False,
            strategy="md_analysis_rework_or_negative_result_required",
            actions=[
                "return_to_trajectory_analysis_inputs",
                "record_negative_or_inconclusive_md_result",
            ],
            gate_result=_blocked_gate(
                failure,
                blockers=[
                    "analysis_failure_review_required",
                    "do_not_retry_md_without_analysis_evidence",
                ],
                message="MD analysis failure requires rework or negative-result handling.",
            ),
        )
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
            strategy="md_stability_retry_preparation_required",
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
            message="MD stability recovery requires method and resource review.",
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
    strategy: str = "md_recovery_review_required",
    blockers: list[str],
    actions: list[str],
    message: str = "MD recovery requires review before any retry or side effect.",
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
