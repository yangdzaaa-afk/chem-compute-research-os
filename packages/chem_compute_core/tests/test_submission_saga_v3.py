from __future__ import annotations

from datetime import timedelta

from test_submission_gate_v3 import NOW, _request

import chem_compute_core as core


def _advance_request(
    step: core.SubmissionSagaV3Step,
    index: int,
    *,
    gate_decision_sha256: str | None = None,
    scheduler_job_id: str | None = None,
    evidence_ref: str | None = None,
    failure_reason: str | None = None,
) -> core.SubmissionSagaV3AdvanceRequest:
    return core.SubmissionSagaV3AdvanceRequest(
        campaign_id="campaign.fixture",
        task_key="task.vasp.fixture",
        step=step,
        idempotency_key=f"submission-v3.{index}",
        occurred_at=NOW + timedelta(seconds=index),
        authorization_ref="authorization.fixture",
        runner_profile_ref="runner.vasp.fixture",
        staged_manifest_sha256=_request().staged_readback.manifest.content_sha256,
        payload_sha256=f"{index:064x}",
        gate_decision_sha256=gate_decision_sha256,
        scheduler_job_id=scheduler_job_id,
        evidence_ref=evidence_ref,
        failure_reason=failure_reason,
    )


def _admitted_projection() -> tuple[
    core.SubmissionSagaV3Projection,
    core.SubmissionGateV3,
]:
    gate = core.evaluate_submission_gate_v3(_request())
    projection = core.empty_submission_saga_v3(
        campaign_id="campaign.fixture",
        task_key="task.vasp.fixture",
    )
    for index, step in enumerate(
        (
            core.SubmissionSagaV3Step.LOCAL_READBACK,
            core.SubmissionSagaV3Step.STAGE_INPUTS,
            core.SubmissionSagaV3Step.STAGED_READBACK,
            core.SubmissionSagaV3Step.FINAL_ADMIT,
        ),
        start=1,
    ):
        result = core.advance_submission_saga_v3(
            projection,
            _advance_request(
                step,
                index,
                gate_decision_sha256=(
                    gate.decision_sha256 if step is core.SubmissionSagaV3Step.FINAL_ADMIT else None
                ),
            ),
            gate_decision=(gate if step is core.SubmissionSagaV3Step.FINAL_ADMIT else None),
        )
        assert result.status == "committed"
        assert result.projection is not None
        projection = result.projection
    return projection, gate


def test_submission_saga_v3_preserves_submit_side_effect_after_evidence_failure() -> None:
    gate = core.evaluate_submission_gate_v3(_request())
    projection = core.empty_submission_saga_v3(
        campaign_id="campaign.fixture",
        task_key="task.vasp.fixture",
    )
    steps = (
        core.SubmissionSagaV3Step.LOCAL_READBACK,
        core.SubmissionSagaV3Step.STAGE_INPUTS,
        core.SubmissionSagaV3Step.STAGED_READBACK,
        core.SubmissionSagaV3Step.FINAL_ADMIT,
        core.SubmissionSagaV3Step.SUBMIT_INTENT,
        core.SubmissionSagaV3Step.SUBMIT,
        core.SubmissionSagaV3Step.BIND_JOB,
    )
    for index, step in enumerate(steps, start=1):
        result = core.advance_submission_saga_v3(
            projection,
            _advance_request(
                step,
                index,
                gate_decision_sha256=(
                    gate.decision_sha256 if step is core.SubmissionSagaV3Step.FINAL_ADMIT else None
                ),
                scheduler_job_id=(
                    "job-193-fixture"
                    if step
                    in {
                        core.SubmissionSagaV3Step.SUBMIT,
                        core.SubmissionSagaV3Step.BIND_JOB,
                    }
                    else None
                ),
            ),
            gate_decision=(gate if step is core.SubmissionSagaV3Step.FINAL_ADMIT else None),
        )
        assert result.status == "committed"
        assert result.projection is not None
        projection = result.projection

    failed = core.advance_submission_saga_v3(
        projection,
        _advance_request(
            core.SubmissionSagaV3Step.COMPENSATE,
            8,
            failure_reason="provenance_store_unavailable",
        ),
    )

    assert failed.status == "committed"
    assert failed.projection is not None
    assert failed.projection.state is core.SubmissionSagaV3State.FAILED_AFTER_SUBMIT
    assert failed.projection.scheduler_job_id == "job-193-fixture"
    assert failed.projection.submission_performed is True
    assert failed.projection.resubmission_permitted is False

    replay_submit = core.advance_submission_saga_v3(
        failed.projection,
        _advance_request(core.SubmissionSagaV3Step.SUBMIT, 9),
    )
    assert replay_submit.status == "failed"
    assert replay_submit.failure_class == "illegal_transition"
    assert replay_submit.projection is None


def test_submission_saga_v3_marks_unknown_submit_outcome_as_non_retryable() -> None:
    gate = core.evaluate_submission_gate_v3(_request())
    projection = core.empty_submission_saga_v3(
        campaign_id="campaign.fixture",
        task_key="task.vasp.fixture",
    )
    for index, step in enumerate(
        (
            core.SubmissionSagaV3Step.LOCAL_READBACK,
            core.SubmissionSagaV3Step.STAGE_INPUTS,
            core.SubmissionSagaV3Step.STAGED_READBACK,
            core.SubmissionSagaV3Step.FINAL_ADMIT,
        ),
        start=1,
    ):
        result = core.advance_submission_saga_v3(
            projection,
            _advance_request(
                step,
                index,
                gate_decision_sha256=(
                    gate.decision_sha256 if step is core.SubmissionSagaV3Step.FINAL_ADMIT else None
                ),
            ),
            gate_decision=(gate if step is core.SubmissionSagaV3Step.FINAL_ADMIT else None),
        )
        assert result.status == "committed"
        assert result.projection is not None
        projection = result.projection

    intent = core.advance_submission_saga_v3(
        projection,
        _advance_request(core.SubmissionSagaV3Step.SUBMIT_INTENT, 5),
    )
    assert intent.status == "committed"
    assert intent.projection is not None
    assert intent.projection.state is core.SubmissionSagaV3State.SUBMITTING
    assert intent.projection.submission_attempted is True
    assert intent.projection.submission_performed is False
    assert intent.projection.resubmission_permitted is False

    unknown = core.advance_submission_saga_v3(
        intent.projection,
        _advance_request(
            core.SubmissionSagaV3Step.SUBMIT_RESULT_UNKNOWN,
            6,
            failure_reason="runner_submit_failed:TimeoutError",
        ),
    )

    assert unknown.status == "committed"
    assert unknown.projection is not None
    assert unknown.projection.state is core.SubmissionSagaV3State.SUBMISSION_RESULT_UNKNOWN
    assert unknown.projection.submission_attempted is True
    assert unknown.projection.submission_performed is False
    assert unknown.projection.resubmission_permitted is False
    assert unknown.projection.failure_reason == "runner_submit_failed:TimeoutError"

    replay_submit = core.advance_submission_saga_v3(
        unknown.projection,
        _advance_request(core.SubmissionSagaV3Step.SUBMIT, 7, scheduler_job_id="job-retry"),
    )
    assert replay_submit.status == "failed"
    assert replay_submit.failure_class == "illegal_transition"


def test_submission_saga_v3_rejects_gate_hash_rebinding_after_admission() -> None:
    projection, gate = _admitted_projection()

    result = core.advance_submission_saga_v3(
        projection,
        _advance_request(
            core.SubmissionSagaV3Step.SUBMIT_INTENT,
            5,
            gate_decision_sha256="f" * 64,
        ),
    )

    assert gate.decision_sha256 != "f" * 64
    assert result.status == "failed"
    assert result.failure_class == "gate_decision_hash_mismatch"
    assert result.projection is None


def test_submission_saga_v3_rejects_scheduler_job_rebinding_after_bind() -> None:
    projection, _gate = _admitted_projection()
    for index, step in enumerate(
        (
            core.SubmissionSagaV3Step.SUBMIT_INTENT,
            core.SubmissionSagaV3Step.SUBMIT,
            core.SubmissionSagaV3Step.BIND_JOB,
        ),
        start=5,
    ):
        result = core.advance_submission_saga_v3(
            projection,
            _advance_request(
                step,
                index,
                scheduler_job_id=(
                    None if step is core.SubmissionSagaV3Step.SUBMIT_INTENT else "job-193-fixture"
                ),
            ),
        )
        assert result.status == "committed"
        assert result.projection is not None
        projection = result.projection

    rebound = core.advance_submission_saga_v3(
        projection,
        _advance_request(
            core.SubmissionSagaV3Step.RECORD_EVIDENCE,
            8,
            scheduler_job_id="job-193-rebound",
            evidence_ref="evidence.fixture",
        ),
    )

    assert rebound.status == "failed"
    assert rebound.failure_class == "scheduler_job_id_mismatch"
    assert rebound.projection is None
