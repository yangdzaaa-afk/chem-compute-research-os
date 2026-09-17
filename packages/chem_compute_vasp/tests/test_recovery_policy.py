import pytest
from chem_compute_core.contracts import FailureRecord, GateStatus

from chem_compute_vasp import classify_vasp_failure


@pytest.mark.parametrize(
    ("failure_type", "strategy", "required_blocker"),
    [
        (
            "scf_nonconverged",
            "vasp_recovery_review_required",
            "method_profile_review_required",
        ),
        (
            "stale_static_from_relax",
            "vasp_static_from_relax_review_required",
            "fresh_relax_evidence_required",
        ),
        (
            "missing_artifact_outcar",
            "vasp_artifact_recollection_review_required",
            "artifact_manifest_review_required",
        ),
        (
            "queue_failure_scheduler_unavailable",
            "vasp_queue_failure_review_required",
            "runner_status_evidence_required",
        ),
    ],
)
def test_vasp_recovery_policy_returns_review_only_decisions(
    failure_type: str,
    strategy: str,
    required_blocker: str,
) -> None:
    recovery = classify_vasp_failure(
        FailureRecord(
            run_id=f"run.vasp.recovery.{failure_type}",
            failure_type=failure_type,
            message="fixture failure for recovery policy coverage",
            evidence_refs=[f"evidence.vasp.recovery.{failure_type}"],
        )
    )
    dumped = recovery.model_dump(mode="json")

    assert recovery.recoverable is True
    assert recovery.strategy == strategy
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED
    assert required_blocker in recovery.gate_result.blockers
    assert "RunHandle" not in dumped
    assert "scheduler_submit_permitted" not in dumped


def test_vasp_recovery_policy_returns_negative_result_boundary_for_missing_reference() -> None:
    recovery = classify_vasp_failure(
        FailureRecord(
            run_id="run.vasp.recovery.reference",
            failure_type="reference_state_missing",
            message="reference state is unavailable",
            evidence_refs=["evidence.vasp.recovery.reference"],
        )
    )

    assert recovery.recoverable is False
    assert recovery.strategy == "vasp_science_blocked"
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED
    assert "reference_state_required" in recovery.gate_result.blockers
