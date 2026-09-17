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
