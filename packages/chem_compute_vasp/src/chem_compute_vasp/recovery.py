from __future__ import annotations

from chem_compute_core.contracts import (
    FailureRecord,
    GateResult,
    GateStatus,
    RecoveryPlan,
    Severity,
)
from chem_compute_core.recovery_receipts import RecoveryProposalReceipt, build_recovery_proposal


def classify_vasp_failure(failure: FailureRecord) -> RecoveryPlan:
    failure_type = failure.failure_type.casefold()
    if "stale" in failure_type and "static" in failure_type:
        return _recovery_review_plan(
            failure,
            failure_class="stale_static",
            strategy="vasp_static_from_relax_review_required",
            blockers=[
                "fresh_relax_evidence_required",
                "final_input_approval_required",
                "authorization_required_before_retry",
            ],
            actions=[
                "verify_relax_to_static_lineage",
                "build_static_from_relax_recovery_proposal",
                "rerun_only_after_authorization",
            ],
        )
    if "missing" in failure_type and "artifact" in failure_type:
        return _recovery_review_plan(
            failure,
            failure_class="missing_artifact",
            strategy="vasp_artifact_recollection_review_required",
            blockers=[
                "artifact_manifest_review_required",
                "artifact_collection_authorization_required",
            ],
            actions=[
                "verify_required_artifact_roles",
                "request_authorized_artifact_recollection",
                "reparse_only_after_artifact_receipts_are_complete",
            ],
        )
    if "queue" in failure_type or "scheduler" in failure_type:
        return _recovery_review_plan(
            failure,
            failure_class="queue_or_scheduler_failure",
            strategy="vasp_queue_failure_review_required",
            blockers=[
                "runner_status_evidence_required",
                "authorization_required_before_retry",
            ],
            actions=[
                "inspect_runner_queue_failure_evidence",
                "requeue_only_after_authorization",
            ],
        )
    if "scf" in failure_type or "ionic" in failure_type or "nonconverged" in failure_type:
        return _recovery_review_plan(
            failure,
            failure_class="scf_or_ionic_nonconvergence",
            blockers=[
                "method_profile_review_required",
                "authorization_required_before_retry",
            ],
            actions=[
                "review_method_profile_before_retry",
                "route_to_vasp_recovery_handler",
                "rerun_only_after_authorization",
            ],
        )
    if "parser" in failure_type:
        return _recovery_review_plan(
            failure,
            failure_class="parser_failure",
            blockers=["parser_quality_review_required"],
            actions=[
                "rerun_parser_with_bounded_fixture",
                "route_parser_gap_to_repair_admission",
            ],
        )
    if "reference" in failure_type:
        return RecoveryPlan(
            recoverable=False,
            strategy="vasp_science_blocked",
            actions=["return_to_reference_state_review"],
            gate_result=_blocked_gate(
                failure,
                blockers=["reference_state_required"],
                message="VASP result qualification is blocked by missing reference state.",
            ),
            proposal_receipt=_build_proposal(
                failure,
                failure_class="reference_state_missing",
                suggested_action="return_to_reference_state_review",
                expected_side_effects=(
                    "no scheduler stop, input patch, or resubmission",
                    "scientific review remains required before any new calculation",
                ),
                evidence_ceiling="recovery_advice_only",
                recoverable=False,
            ),
        )
    return RecoveryPlan(
        recoverable=False,
        strategy="vasp_terminal_review_required",
        actions=["route_failure_to_operator_review"],
        gate_result=_blocked_gate(
            failure,
            blockers=["unclassified_vasp_failure"],
            message="VASP failure requires operator classification before recovery.",
        ),
        proposal_receipt=_build_proposal(
            failure,
            failure_class="unclassified_vasp_failure",
            suggested_action="route_failure_to_operator_review",
            expected_side_effects=(
                "no scheduler stop, input patch, or resubmission",
                "operator classification is required before any action",
            ),
            evidence_ceiling="recovery_advice_only",
            recoverable=False,
        ),
    )


def _recovery_review_plan(
    failure: FailureRecord,
    *,
    failure_class: str,
    strategy: str = "vasp_recovery_review_required",
    blockers: list[str],
    actions: list[str],
) -> RecoveryPlan:
    return RecoveryPlan(
        recoverable=True,
        strategy=strategy,
        actions=actions,
        gate_result=_blocked_gate(
            failure,
            blockers=blockers,
            message="VASP recovery requires review before any retry or side effect.",
        ),
        proposal_receipt=_build_proposal(
            failure,
            failure_class=failure_class,
            suggested_action=actions[0],
            expected_side_effects=_expected_side_effects(actions[0]),
            evidence_ceiling="recovery_advice_only",
            recoverable=True,
        ),
    )


def _build_proposal(
    failure: FailureRecord,
    *,
    failure_class: str,
    suggested_action: str,
    expected_side_effects: tuple[str, ...],
    evidence_ceiling: str,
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
        evidence_ceiling=evidence_ceiling,
        failure_snapshot_id=failure.snapshot_id,
        failure_snapshot_sha256=failure.snapshot_sha256,
    )


def _expected_side_effects(action: str) -> tuple[str, ...]:
    action_key = action.casefold()
    if any(term in action_key for term in ("recollect", "artifact")):
        proposed = "read declared parent artifacts and record a new collection receipt"
    elif any(term in action_key for term in ("retry", "rerun", "restart", "requeue")):
        proposed = "create a new isolated attempt and submit it only after authorization"
    elif any(term in action_key for term in ("patch", "build")):
        proposed = "prepare changed inputs in a new isolated scope after review"
    elif "parser" in action_key:
        proposed = "read existing output and record a bounded parser replay receipt"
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
        gate_id=f"vasp.recovery.{failure.run_id}",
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
