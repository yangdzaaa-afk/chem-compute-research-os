from __future__ import annotations

from datetime import UTC, datetime

from chem_compute_core.submission_gate import (
    SubmissionGateBlockerCode,
    SubmissionGateRequest,
    SubmissionGateStatus,
    SubmissionHashBinding,
    evaluate_submission_gate,
)
from chem_compute_core.submission_saga import (
    SubmissionSagaAdvanceRequest,
    SubmissionSagaState,
    SubmissionSagaStep,
    advance_submission_saga,
    empty_submission_saga,
)

NOW = datetime(2026, 7, 21, 16, 0, tzinfo=UTC)
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64


def _admitted_request(**overrides: object) -> SubmissionGateRequest:
    payload = {
        "campaign_id": "campaign.a",
        "task_key": "task.1",
        "requested_at": NOW,
        "authorization_ref": "auth.task-0176",
        "runner_profile_ref": "runner.yzw-cluster.slurm",
        "ticket_runner_profile_ref": "runner.yzw-cluster.slurm",
        "fencing_token": 3,
        "highest_fencing_token": 3,
        "parent_ready": True,
        "active_duplicate": False,
        "requested_cpus": 48,
        "budget_cpus": 64,
        "structure_hash": SHA_A,
        "restart_hash": SHA_B,
        "expected_restart_hash": SHA_B,
        "script_hash": SHA_C,
        "expected_script_hash": SHA_C,
        "input_hashes": (SubmissionHashBinding(label="POSCAR", sha256=SHA_A),),
        "expected_input_hashes": (SubmissionHashBinding(label="POSCAR", sha256=SHA_A),),
        "purpose": "submit NEB",
    }
    payload.update(overrides)
    return SubmissionGateRequest(**payload)


def test_submission_gate_admits_complete_request() -> None:
    decision = evaluate_submission_gate(_admitted_request())
    assert decision.status is SubmissionGateStatus.ADMITTED
    assert decision.can_submit is True
    assert decision.can_promote_to_success is False
    assert decision.can_release_claim is False
    assert decision.blockers == ()


def test_submission_gate_blocks_multiple_missing_conditions() -> None:
    decision = evaluate_submission_gate(
        _admitted_request(
            active_duplicate=True,
            parent_ready=False,
            requested_cpus=128,
            structure_hash=None,
            script_hash=SHA_A,
            fencing_token=1,
            highest_fencing_token=3,
            runner_profile_ref="runner.other",
        )
    )
    assert decision.status is SubmissionGateStatus.BLOCKED
    assert decision.can_submit is False
    codes = set(decision.blockers)
    assert SubmissionGateBlockerCode.DUPLICATE_ACTIVE_TASK in codes
    assert SubmissionGateBlockerCode.PARENT_NOT_READY in codes
    assert SubmissionGateBlockerCode.RESOURCE_BUDGET_EXCEEDED in codes
    assert SubmissionGateBlockerCode.MISSING_STRUCTURE_HASH in codes
    assert SubmissionGateBlockerCode.SCRIPT_HASH_MISMATCH in codes
    assert SubmissionGateBlockerCode.FENCING_TOKEN_STALE in codes
    assert SubmissionGateBlockerCode.AUTHORIZATION_PROFILE_MISMATCH in codes


def test_submission_gate_blocks_missing_fencing_state() -> None:
    decision = evaluate_submission_gate(
        _admitted_request(fencing_token=None, highest_fencing_token=None)
    )

    assert decision.status is SubmissionGateStatus.BLOCKED
    assert decision.can_submit is False
    assert SubmissionGateBlockerCode.MISSING_FENCING_TOKEN in decision.blockers


def test_submission_saga_happy_path_is_idempotent_and_profile_bound() -> None:
    gate = evaluate_submission_gate(_admitted_request())
    projection = empty_submission_saga(campaign_id="campaign.a", task_key="task.1")

    admit = advance_submission_saga(
        projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.ADMIT,
            idempotency_key="admit-1",
            occurred_at=NOW,
            authorization_ref="auth.task-0176",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_A,
            gate_decision_sha256=gate.decision_sha256,
        ),
        gate_decision=gate,
    )
    assert admit.status == "committed"
    assert admit.projection is not None
    assert admit.projection.state is SubmissionSagaState.ADMITTED

    replay = advance_submission_saga(
        admit.projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.ADMIT,
            idempotency_key="admit-1",
            occurred_at=NOW,
            authorization_ref="auth.task-0176",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_A,
            gate_decision_sha256=gate.decision_sha256,
        ),
        gate_decision=gate,
    )
    assert replay.status == "idempotent_replay"

    projection = admit.projection
    for step, key in (
        (SubmissionSagaStep.STAGE_SCRIPT, "script-1"),
        (SubmissionSagaStep.UPLOAD_INPUTS, "upload-1"),
        (SubmissionSagaStep.SUBMIT, "submit-1"),
    ):
        result = advance_submission_saga(
            projection,
            SubmissionSagaAdvanceRequest(
                campaign_id="campaign.a",
                task_key="task.1",
                step=step,
                idempotency_key=key,
                occurred_at=NOW,
                authorization_ref="auth.task-0176",
                runner_profile_ref="runner.yzw-cluster.slurm",
                payload_sha256=SHA_B,
            ),
        )
        assert result.status == "committed"
        assert result.projection is not None
        projection = result.projection

    bind = advance_submission_saga(
        projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.BIND_JOB,
            idempotency_key="job-1",
            occurred_at=NOW,
            authorization_ref="auth.task-0176",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_C,
            scheduler_job_id="41599",
        ),
    )
    assert bind.status == "committed"
    assert bind.projection is not None
    assert bind.projection.scheduler_job_id == "41599"

    evidence = advance_submission_saga(
        bind.projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.RECORD_EVIDENCE,
            idempotency_key="evidence-1",
            occurred_at=NOW,
            authorization_ref="auth.task-0176",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_A,
            evidence_ref="evidence.package.001",
        ),
    )
    assert evidence.status == "committed"
    assert evidence.projection is not None
    assert evidence.projection.state is SubmissionSagaState.EVIDENCE_RECORDED
    assert evidence.projection.can_promote_to_success is False


def test_submission_saga_rejects_profile_bypass_and_illegal_transition() -> None:
    gate = evaluate_submission_gate(_admitted_request())
    projection = empty_submission_saga(campaign_id="campaign.a", task_key="task.1")
    admitted = advance_submission_saga(
        projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.ADMIT,
            idempotency_key="admit-1",
            occurred_at=NOW,
            authorization_ref="auth.task-0176",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_A,
            gate_decision_sha256=gate.decision_sha256,
        ),
        gate_decision=gate,
    )
    assert admitted.projection is not None

    bypass = advance_submission_saga(
        admitted.projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.STAGE_SCRIPT,
            idempotency_key="script-bypass",
            occurred_at=NOW,
            authorization_ref="auth.other",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_B,
        ),
    )
    assert bypass.status == "failed"
    assert bypass.failure_class == "authorization_receipt_mismatch"

    illegal = advance_submission_saga(
        admitted.projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.SUBMIT,
            idempotency_key="skip-ahead",
            occurred_at=NOW,
            authorization_ref="auth.task-0176",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_B,
        ),
    )
    assert illegal.status == "failed"
    assert illegal.failure_class == "illegal_transition"


def test_submission_saga_rejects_conflicting_idempotency_replay() -> None:
    gate = evaluate_submission_gate(_admitted_request())
    projection = empty_submission_saga(campaign_id="campaign.a", task_key="task.1")
    admitted = advance_submission_saga(
        projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.ADMIT,
            idempotency_key="admit-1",
            occurred_at=NOW,
            authorization_ref="auth.task-0176",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_A,
            gate_decision_sha256=gate.decision_sha256,
        ),
        gate_decision=gate,
    )
    assert admitted.projection is not None

    conflict = advance_submission_saga(
        admitted.projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.ADMIT,
            idempotency_key="admit-1",
            occurred_at=NOW,
            authorization_ref="auth.task-0176",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_B,
            gate_decision_sha256=gate.decision_sha256,
        ),
        gate_decision=gate,
    )

    assert conflict.status == "failed"
    assert conflict.failure_class == "idempotency_key_conflict"


def test_submission_saga_compensation_requires_reason() -> None:
    projection = empty_submission_saga(campaign_id="campaign.a", task_key="task.1")
    missing = advance_submission_saga(
        projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.COMPENSATE,
            idempotency_key="comp-1",
            occurred_at=NOW,
            authorization_ref="auth.task-0176",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_A,
        ),
    )
    assert missing.failure_class == "failure_reason_required"

    compensated = advance_submission_saga(
        projection,
        SubmissionSagaAdvanceRequest(
            campaign_id="campaign.a",
            task_key="task.1",
            step=SubmissionSagaStep.COMPENSATE,
            idempotency_key="comp-2",
            occurred_at=NOW,
            authorization_ref="auth.task-0176",
            runner_profile_ref="runner.yzw-cluster.slurm",
            payload_sha256=SHA_A,
            failure_reason="preflight failed",
        ),
    )
    assert compensated.status == "committed"
    assert compensated.projection is not None
    assert compensated.projection.state is SubmissionSagaState.COMPENSATED


def test_fake_store_runs_recoverable_path() -> None:
    from chem_compute_ops.submission_saga_store import InMemorySubmissionSagaStore

    store = InMemorySubmissionSagaStore()
    gate = evaluate_submission_gate(_admitted_request())
    result = store.run_to_submit(
        campaign_id="campaign.a",
        task_key="task.1",
        gate_decision=gate,
        authorization_ref="auth.task-0176",
        runner_profile_ref="runner.yzw-cluster.slurm",
        occurred_at=NOW,
    )
    assert result.projection is not None
    assert result.projection.state is SubmissionSagaState.SUBMITTED
    assert result.projection.authorization_ref == "auth.task-0176"
