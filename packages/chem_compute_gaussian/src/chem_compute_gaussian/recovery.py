from __future__ import annotations

from chem_compute_core.contracts import (
    FailureRecord,
    GateResult,
    GateStatus,
    RecoveryPlan,
    Severity,
)
from chem_compute_core.recovery_receipts import RecoveryProposalReceipt, build_recovery_proposal

from chem_compute_gaussian.toolkit import recovery_options

_FAILURE_CLASS_ALIASES = {
    "scf_failure": "scf_convergence",
    "scf_nonconverged": "scf_convergence",
    "optimization_failure": "opt_convergence",
    "optimization_nonconverged": "opt_convergence",
    "opt_nonconverged": "opt_convergence",
    "frequency_data_missing": "frequency_failure",
    "frequency_failure": "frequency_failure",
    "freq_failure": "frequency_failure",
    "frequencies_missing": "frequency_failure",
    "imaginary_frequency_count_mismatch": "frequency_validation_failed",
    "imaginary_frequency_mismatch": "frequency_validation_failed",
    "irc_endpoint_unbound": "frequency_validation_failed",
    "ts_mode_invalid": "frequency_validation_failed",
    "malformed_output": "malformed_output",
    "parser_incomplete": "malformed_output",
    "partial_log": "malformed_output",
    "truncated_output": "malformed_output",
    "citation_missing": "evidence_gap",
    "method_profile_missing": "evidence_gap",
    "reference_state_missing": "evidence_gap",
    "thermochemistry_reference_missing": "evidence_gap",
    "walltime": "walltime_exceeded",
    "scheduler_timeout": "walltime_exceeded",
    "slurm_timeout": "walltime_exceeded",
    "timeout": "walltime_exceeded",
    "out_of_memory": "memory_error",
}

_ACTION_OVERRIDES = {
    "evidence_gap": ["record_evidence_gap", "bind_reference_state_or_citation"],
    "frequency_failure": [
        "rerun_frequency_from_valid_checkpoint",
        "validate_frequency_job_scope",
    ],
    "frequency_validation_failed": [
        "record_frequency_validation_failure",
        "open_method_profile_review",
    ],
    "malformed_output": [
        "recollect_complete_output_artifacts",
        "rerun_parser_with_full_log",
    ],
    "walltime_exceeded": [
        "increase_walltime_or_checkpoint_restart",
        "reduce_scope_before_rerun",
    ],
}

_CHECKPOINT_RETRY_CLASSES = {
    "frequency_failure",
    "link9999",
    "opt_convergence",
}

_RESOURCE_RETRY_CLASSES = {
    "memory_error",
    "walltime_exceeded",
}

_ROUTE_OR_INPUT_RETRY_CLASSES = {
    "basis_error",
    "input_parse_error",
    "scf_convergence",
    "syntax_error",
}

_RETRY_PREPARATION_CLASSES = (
    _CHECKPOINT_RETRY_CLASSES | _RESOURCE_RETRY_CLASSES | _ROUTE_OR_INPUT_RETRY_CLASSES
)

_NEGATIVE_OR_SCIENCE_BLOCKED_CLASSES = {
    "evidence_gap",
    "frequency_validation_failed",
}

_ARTIFACT_RECOLLECTION_CLASSES = {
    "malformed_output",
}


def classify_gaussian_failure(failure: FailureRecord) -> RecoveryPlan:
    failure_class = _FAILURE_CLASS_ALIASES.get(failure.failure_type, failure.failure_type)
    actions = _actions_for_failure_class(failure_class)
    recoverable, strategy, blockers = _policy_for_failure_class(failure_class)
    status = GateStatus.NOT_APPLICABLE if failure_class == "none" else GateStatus.BLOCKED
    severity = Severity.INFO if failure_class == "none" else Severity.HIGH
    gate = GateResult(
        gate_id=f"gaussian.recovery.{failure.run_id}",
        status=status,
        severity=severity,
        message=_message_for_strategy(strategy),
        evidence_refs=list(failure.evidence_refs),
        blockers=blockers,
        recommendations=actions,
    )
    return RecoveryPlan(
        recoverable=recoverable,
        strategy=strategy,
        actions=actions,
        gate_result=gate,
        proposal_receipt=(
            None
            if failure_class == "none"
            else _build_proposal(
                failure,
                failure_class=failure_class,
                suggested_action=actions[0],
                expected_side_effects=_expected_side_effects(actions[0]),
                recoverable=recoverable,
            )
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
        evidence_ceiling="gaussian_recovery_advice_only",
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


def _actions_for_failure_class(failure_class: str) -> list[str]:
    if failure_class in _ACTION_OVERRIDES:
        return list(_ACTION_OVERRIDES[failure_class])
    options = recovery_options(failure_class)
    actions = [str(option.get("action")) for option in options if option.get("action")]
    return _dedupe(actions or ["manual_log_review"])


def _policy_for_failure_class(failure_class: str) -> tuple[bool, str, list[str]]:
    if failure_class == "none":
        return False, "gaussian_no_failure_detected", []

    if failure_class in _ARTIFACT_RECOLLECTION_CLASSES:
        return (
            True,
            "gaussian_artifact_recollection_required",
            [
                "parser_quality_review_required",
                "complete_artifact_manifest_required",
            ],
        )

    if failure_class in _NEGATIVE_OR_SCIENCE_BLOCKED_CLASSES:
        blockers = [
            "scientific_review_required_before_new_calculation",
        ]
        if failure_class == "evidence_gap":
            blockers.append("evidence_binding_required")
        else:
            blockers.append("do_not_auto_relabel_stationary_point")
        return False, "gaussian_negative_or_science_blocked", blockers

    if failure_class in _RETRY_PREPARATION_CLASSES:
        blockers = [
            "review_method_profile_before_retry",
            "authorized_real_compute_required_before_rerun",
        ]
        if failure_class in _CHECKPOINT_RETRY_CLASSES:
            blockers.append("checkpoint_integrity_required_before_restart")
        if failure_class in _RESOURCE_RETRY_CLASSES:
            blockers.append("resource_budget_review_required")
        if failure_class in _ROUTE_OR_INPUT_RETRY_CLASSES:
            blockers.append("input_or_route_review_required")
        return True, "gaussian_retry_preparation_requires_review", blockers

    return (
        False,
        "gaussian_manual_triage_required",
        [
            "failure_class_unmapped",
            "human_review_required_before_recovery",
        ],
    )


def _message_for_strategy(strategy: str) -> str:
    messages = {
        "gaussian_artifact_recollection_required": (
            "Gaussian output evidence is incomplete; collect or reparse artifacts before rerun."
        ),
        "gaussian_manual_triage_required": (
            "Gaussian failure class is not mapped to an automatic recovery policy."
        ),
        "gaussian_negative_or_science_blocked": (
            "Gaussian result cannot be recovered by retry without scientific review."
        ),
        "gaussian_no_failure_detected": "No Gaussian failure was detected for recovery.",
        "gaussian_retry_preparation_requires_review": (
            "Gaussian retry preparation is blocked until review and compute authorization."
        ),
    }
    return messages[strategy]


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))
