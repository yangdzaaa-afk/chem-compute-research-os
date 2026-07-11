from __future__ import annotations

from chem_compute_core.contracts import (
    FailureRecord,
    GateResult,
    GateStatus,
    RecoveryPlan,
    Severity,
)


def classify_vasp_failure(failure: FailureRecord) -> RecoveryPlan:
    failure_type = failure.failure_type.casefold()
    if "stale" in failure_type and "static" in failure_type:
        return _recovery_review_plan(
            failure,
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
    )


def _recovery_review_plan(
    failure: FailureRecord,
    *,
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
