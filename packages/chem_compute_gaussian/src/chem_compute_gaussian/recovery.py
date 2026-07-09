from __future__ import annotations

from chem_compute_core.contracts import (
    FailureRecord,
    GateResult,
    GateStatus,
    RecoveryPlan,
    Severity,
)

from chem_compute_gaussian.toolkit import recovery_options

_FAILURE_CLASS_ALIASES = {
    "scf_failure": "scf_convergence",
    "scf_nonconverged": "scf_convergence",
    "ts_mode_invalid": "ts_mode_invalid",
    "irc_endpoint_unbound": "irc_endpoint_unbound",
    "parser_incomplete": "parser_incomplete",
    "citation_missing": "citation_missing",
}


def classify_gaussian_failure(failure: FailureRecord) -> RecoveryPlan:
    failure_class = _FAILURE_CLASS_ALIASES.get(failure.failure_type, failure.failure_type)
    options = recovery_options(failure_class)
    actions = [str(option.get("action")) for option in options if option.get("action")]
    blockers = [
        "review_method_profile_before_retry",
        "authorized_real_compute_required_before_rerun",
    ]
    if failure_class in {
        "ts_mode_invalid",
        "irc_endpoint_unbound",
        "parser_incomplete",
        "citation_missing",
    }:
        blockers.append("human_review_required_before_recovery")
    gate = GateResult(
        gate_id=f"gaussian.recovery.{failure.run_id}",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="Gaussian recovery is a local proposal and cannot rerun automatically.",
        evidence_refs=list(failure.evidence_refs),
        blockers=blockers,
        recommendations=actions or ["manual_log_review"],
    )
    return RecoveryPlan(
        recoverable=bool(actions),
        strategy="gaussian_recovery_review_required",
        actions=actions,
        gate_result=gate,
    )
