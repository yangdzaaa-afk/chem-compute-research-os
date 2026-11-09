from __future__ import annotations

from chem_compute_core.contracts import FailureRecord, GateStatus

from chem_compute_md import classify_md_failure


def _failure(failure_type: str) -> FailureRecord:
    return FailureRecord(
        run_id=f"run.fixture.md.{failure_type}",
        failure_type=failure_type,
        message=f"fixture failure: {failure_type}",
        evidence_refs=[f"evidence.fixture.md.{failure_type}"],
    )


def _blockers(failure_type: str) -> list[str]:
    plan = classify_md_failure(_failure(failure_type))
    assert plan.gate_result is not None
    return list(plan.gate_result.blockers)


def test_md_recovery_classifies_unstable_simulation_as_retry_preparation() -> None:
    plan = classify_md_failure(_failure("unstable_energy_drift"))

    assert plan.recoverable is True
    assert plan.strategy == "md_stability_retry_preparation_required"
    assert "stability_review_required" in _blockers("unstable_energy_drift")
    assert "review_timestep_thermostat_barostat_before_retry" in plan.actions
    assert plan.gate_result is not None
    assert plan.gate_result.status == GateStatus.BLOCKED


def test_md_recovery_classifies_missing_trajectory_as_recollection() -> None:
    plan = classify_md_failure(_failure("missing_trajectory_artifact"))

    assert plan.recoverable is True
    assert plan.strategy == "md_artifact_recollection_required"
    assert "trajectory_artifact_recollection_required" in _blockers(
        "missing_trajectory_artifact"
    )
    assert "recollect_declared_trajectory_artifacts_after_authorization" in plan.actions


def test_md_recovery_classifies_backend_failure_as_retry_preparation() -> None:
    plan = classify_md_failure(_failure("backend_launch_failed"))

    assert plan.recoverable is True
    assert plan.strategy == "md_backend_retry_preparation_required"
    assert "backend_environment_review_required" in _blockers("backend_launch_failed")
    assert "retry_backend_package_only_after_authorization" in plan.actions


def test_md_recovery_classifies_analysis_failure_as_non_retryable_rework() -> None:
    plan = classify_md_failure(_failure("analysis_unit_system_not_supported"))

    assert plan.recoverable is False
    assert plan.strategy == "md_analysis_rework_or_negative_result_required"
    assert "analysis_failure_review_required" in _blockers(
        "analysis_unit_system_not_supported"
    )
    assert "record_negative_or_inconclusive_md_result" in plan.actions


def test_md_recovery_keeps_topology_failures_at_system_preparation_gate() -> None:
    plan = classify_md_failure(_failure("topology_parameter_mismatch"))

    assert plan.recoverable is False
    assert plan.strategy == "md_system_preparation_blocked"
    assert "topology_or_parameterization_review_required" in _blockers(
        "topology_parameter_mismatch"
    )


def test_md_recovery_routes_unknown_failures_to_operator_review() -> None:
    plan = classify_md_failure(_failure("unexpected_fixture_failure"))

    assert plan.recoverable is False
    assert plan.strategy == "md_terminal_review_required"
    assert "unclassified_md_failure" in _blockers("unexpected_fixture_failure")


def test_md_recovery_plan_emits_bounded_review_only_proposal() -> None:
    recovery = classify_md_failure(
        FailureRecord(
            run_id="run.md.parent",
            parent_task_id="task.md.parent",
            attempt_id="attempt.md.parent.1",
            snapshot_id="snapshot.md.parent",
            snapshot_sha256="c" * 64,
            admitted_scopes=("/isolated/md/recovery-1",),
            max_attempts=2,
            attempts_used=0,
            correction_budget=1,
            corrections_used=0,
            failure_type="backend_launch_failed",
            message="fixture failure",
            evidence_refs=["evidence.md.parent"],
        )
    )

    proposal = recovery.proposal_receipt
    assert proposal is not None
    assert proposal.parent_task_id == "task.md.parent"
    assert proposal.parent_run_id == "run.md.parent"
    assert proposal.parent_attempt_id == "attempt.md.parent.1"
    assert proposal.failure_class == "backend_launch_failure"
    assert proposal.suggested_action == recovery.actions[0]
    assert proposal.expected_side_effects
    assert proposal.authorization_required is True
    assert proposal.admitted_scopes == ("/isolated/md/recovery-1",)
    assert (proposal.max_attempts, proposal.attempts_used) == (2, 0)
    assert (proposal.correction_budget, proposal.corrections_used) == (1, 0)
    assert proposal.evidence_ceiling == "md_recovery_advice_only"
    assert proposal.blockers == ()
    assert proposal.side_effects_performed is False
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED


def test_md_legacy_failure_proposal_blocks_without_scope_and_snapshot() -> None:
    proposal = classify_md_failure(_failure("backend_launch_failed")).proposal_receipt

    assert proposal is not None
    assert {
        "parent_task_id_missing",
        "parent_attempt_id_missing",
        "isolated_scope_required",
        "fresh_failure_snapshot_required",
    }.issubset(proposal.blockers)
    assert proposal.side_effects_performed is False
