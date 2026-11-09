from __future__ import annotations

from chem_compute_core.contracts import FailureRecord, GateStatus

import chem_compute_gaussian as gaussian


def _classify(failure_type: str):
    return gaussian.classify_gaussian_failure(
        FailureRecord(
            run_id=f"run.fixture.{failure_type}",
            failure_type=failure_type,
            message=f"Fixture failure for {failure_type}",
            evidence_refs=[f"gate.fixture.{failure_type}"],
        )
    )


def _blockers(failure_type: str) -> set[str]:
    plan = _classify(failure_type)
    assert plan.gate_result is not None
    return set(plan.gate_result.blockers)


def test_gaussian_recovery_policy_keeps_scf_and_optimization_reruns_authorized() -> None:
    scf_plan = _classify("scf_failure")
    opt_plan = _classify("optimization_nonconverged")

    assert scf_plan.recoverable is True
    assert scf_plan.strategy == "gaussian_retry_preparation_requires_review"
    assert "add_scf_xqc" in scf_plan.actions
    assert "authorized_real_compute_required_before_rerun" in _blockers("scf_failure")

    assert opt_plan.recoverable is True
    assert "continue_opt_from_checkpoint" in opt_plan.actions
    assert "checkpoint_integrity_required_before_restart" in _blockers("optimization_nonconverged")


def test_gaussian_recovery_policy_separates_frequency_rerun_from_mode_rejection() -> None:
    frequency_plan = _classify("frequency_failure")
    mode_plan = _classify("imaginary_frequency_mismatch")

    assert frequency_plan.recoverable is True
    assert "rerun_frequency_from_valid_checkpoint" in frequency_plan.actions
    assert "checkpoint_integrity_required_before_restart" in _blockers("frequency_failure")
    assert "authorized_real_compute_required_before_rerun" in _blockers("frequency_failure")

    assert mode_plan.recoverable is False
    assert mode_plan.strategy == "gaussian_negative_or_science_blocked"
    assert "record_frequency_validation_failure" in mode_plan.actions
    assert "authorized_real_compute_required_before_rerun" not in _blockers(
        "imaginary_frequency_mismatch"
    )
    assert "scientific_review_required_before_new_calculation" in _blockers(
        "imaginary_frequency_mismatch"
    )


def test_gaussian_recovery_policy_handles_resource_failures_as_budget_changes() -> None:
    memory_plan = _classify("memory_error")
    walltime_plan = _classify("walltime_exceeded")

    assert memory_plan.recoverable is True
    assert "reduce_parallelism_or_increase_mem" in memory_plan.actions
    assert "resource_budget_review_required" in _blockers("memory_error")

    assert walltime_plan.recoverable is True
    assert "increase_walltime_or_checkpoint_restart" in walltime_plan.actions
    assert "resource_budget_review_required" in _blockers("walltime_exceeded")
    assert "authorized_real_compute_required_before_rerun" in _blockers("walltime_exceeded")


def test_gaussian_recovery_policy_recollects_malformed_output_without_rerun() -> None:
    plan = _classify("parser_incomplete")

    assert plan.recoverable is True
    assert plan.strategy == "gaussian_artifact_recollection_required"
    assert "recollect_complete_output_artifacts" in plan.actions
    assert "authorized_real_compute_required_before_rerun" not in _blockers("parser_incomplete")
    assert "parser_quality_review_required" in _blockers("parser_incomplete")


def test_gaussian_recovery_policy_marks_evidence_gaps_non_retryable() -> None:
    plan = _classify("thermochemistry_reference_missing")

    assert plan.recoverable is False
    assert plan.gate_result is not None
    assert plan.gate_result.status == GateStatus.BLOCKED
    assert plan.strategy == "gaussian_negative_or_science_blocked"
    assert "record_evidence_gap" in plan.actions
    assert "authorized_real_compute_required_before_rerun" not in _blockers(
        "thermochemistry_reference_missing"
    )


def test_gaussian_recovery_plan_emits_bounded_review_only_proposal() -> None:
    recovery = gaussian.classify_gaussian_failure(
        FailureRecord(
            run_id="run.gaussian.parent",
            parent_task_id="task.gaussian.parent",
            attempt_id="attempt.gaussian.parent.1",
            snapshot_id="snapshot.gaussian.parent",
            snapshot_sha256="b" * 64,
            admitted_scopes=("/isolated/gaussian/recovery-1",),
            max_attempts=3,
            attempts_used=1,
            correction_budget=2,
            corrections_used=1,
            failure_type="scf_failure",
            message="fixture failure",
            evidence_refs=["evidence.gaussian.parent"],
        )
    )

    proposal = recovery.proposal_receipt
    assert proposal is not None
    assert proposal.parent_task_id == "task.gaussian.parent"
    assert proposal.parent_run_id == "run.gaussian.parent"
    assert proposal.parent_attempt_id == "attempt.gaussian.parent.1"
    assert proposal.failure_class == "scf_convergence"
    assert proposal.suggested_action == recovery.actions[0]
    assert proposal.expected_side_effects
    assert proposal.authorization_required is True
    assert proposal.admitted_scopes == ("/isolated/gaussian/recovery-1",)
    assert (proposal.max_attempts, proposal.attempts_used) == (3, 1)
    assert (proposal.correction_budget, proposal.corrections_used) == (2, 1)
    assert proposal.evidence_ceiling == "gaussian_recovery_advice_only"
    assert proposal.blockers == ()
    assert proposal.side_effects_performed is False
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED


def test_gaussian_legacy_failure_proposal_blocks_without_scope_and_snapshot() -> None:
    proposal = _classify("scf_failure").proposal_receipt

    assert proposal is not None
    assert {
        "parent_task_id_missing",
        "parent_attempt_id_missing",
        "isolated_scope_required",
        "fresh_failure_snapshot_required",
    }.issubset(proposal.blockers)
    assert proposal.side_effects_performed is False
