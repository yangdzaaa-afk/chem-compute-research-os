from __future__ import annotations

from chem_compute_core.contracts import (
    FailureRecord,
    GateResult,
    GateStatus,
    RecoveryPlan,
    Severity,
)
from chem_compute_core.recovery_receipts import RecoveryProposalReceipt, build_recovery_proposal


def classify_md_failure(failure: FailureRecord) -> RecoveryPlan:
    failure_type = failure.failure_type.casefold()
    if "missing" in failure_type and (
        "trajectory" in failure_type or "artifact" in failure_type
    ):
        return _recovery_review_plan(
            failure,
            failure_class="missing_trajectory_artifact",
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
            failure_class="backend_launch_failure",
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
            proposal_receipt=_build_proposal(
                failure,
                failure_class="analysis_failure",
                suggested_action="return_to_trajectory_analysis_inputs",
                expected_side_effects=_expected_side_effects(
                    "return_to_trajectory_analysis_inputs"
                ),
                recoverable=False,
            ),
        )
    if (
        "sampling" in failure_type
        or "trajectory" in failure_type
        or "statistics" in failure_type
    ):
        return _recovery_review_plan(
            failure,
            failure_class="sampling_or_statistics_failure",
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
            failure_class="unstable_energy_or_drift",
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
            proposal_receipt=_build_proposal(
                failure,
                failure_class="topology_or_parameterization_failure",
                suggested_action="return_to_topology_or_force_field_review",
                expected_side_effects=_expected_side_effects(
                    "return_to_topology_or_force_field_review"
                ),
                recoverable=False,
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
        proposal_receipt=_build_proposal(
            failure,
            failure_class="unclassified_md_failure",
            suggested_action="route_failure_to_operator_review",
            expected_side_effects=_expected_side_effects("route_failure_to_operator_review"),
            recoverable=False,
        ),
    )


def _recovery_review_plan(
    failure: FailureRecord,
    *,
    failure_class: str,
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
        proposal_receipt=_build_proposal(
            failure,
            failure_class=failure_class,
            suggested_action=actions[0],
            expected_side_effects=_expected_side_effects(actions[0]),
            recoverable=True,
        ),
    )


def _build_proposal(
    failure: FailureRecord,
    *,
    failure_class: str,
    suggested_action: str,
    expected_side_effects: tuple[str, ...],
    recoverable: bool,
) -> RecoveryProposalReceipt:
    return build_recovery_proposal(
        parent_task_id=failure.parent_task_id,
        parent_run_id=failure.run_id,
        parent_attempt_id=failure.attempt_id,
        failure_class=failure_class,
        suggested_action=suggested_action,
        expected_side_effects=expected_side_effects,
        admitted_scopes=failure.admitted_scopes,
        max_attempts=(
            failure.max_attempts
            if failure.max_attempts is not None
            else (1 if recoverable else 0)
        ),
        attempts_used=failure.attempts_used,
        correction_budget=failure.correction_budget,
        corrections_used=failure.corrections_used,
        evidence_ceiling="md_recovery_advice_only",
        failure_snapshot_id=failure.snapshot_id,
        failure_snapshot_sha256=failure.snapshot_sha256,
    )


def _expected_side_effects(action: str) -> tuple[str, ...]:
    action_key = action.casefold()
    if any(term in action_key for term in ("recollect", "artifact")):
        proposed = "read declared parent artifacts and record a new collection receipt"
    elif any(term in action_key for term in ("retry", "rerun", "restart", "requeue")):
        proposed = "create a new isolated attempt and submit it only after authorization"
    elif any(term in action_key for term in ("patch", "build", "extend", "increase")):
        proposed = "prepare changed inputs or sampling settings in a new isolated scope"
    elif "parser" in action_key or "analysis" in action_key:
        proposed = "read existing output and record a bounded analysis replay receipt"
    else:
        proposed = "read failure evidence and record an operator review decision"
    return (
        proposed,
        "proposal generation performs no remote command, stop, input write, or submission",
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
