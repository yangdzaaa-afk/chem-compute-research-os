"""In-memory submission saga store for current-source WP-08 tests.

Real scheduler mutation remains a separate authorized task.
"""

from __future__ import annotations

from datetime import datetime
from hashlib import sha256
from typing import Any

from chem_compute_core.submission_gate import SubmissionGateDecision
from chem_compute_core.submission_saga import (
    SubmissionSagaAdvanceRequest,
    SubmissionSagaAdvanceResult,
    SubmissionSagaProjection,
    SubmissionSagaStep,
    advance_submission_saga,
    empty_submission_saga,
)


class InMemorySubmissionSagaStore:
    def __init__(self) -> None:
        self._projections: dict[tuple[str, str], SubmissionSagaProjection] = {}

    def get(self, campaign_id: str, task_key: str) -> SubmissionSagaProjection:
        return self._projections.get(
            (campaign_id, task_key),
            empty_submission_saga(campaign_id=campaign_id, task_key=task_key),
        )

    def advance(
        self,
        request: SubmissionSagaAdvanceRequest,
        *,
        gate_decision: SubmissionGateDecision | None = None,
    ) -> SubmissionSagaAdvanceResult:
        current = self.get(request.campaign_id, request.task_key)
        result = advance_submission_saga(current, request, gate_decision=gate_decision)
        if result.projection is not None and result.status in {
            "committed",
            "idempotent_replay",
        }:
            self._projections[(request.campaign_id, request.task_key)] = result.projection
        return result

    def run_to_submit(
        self,
        *,
        campaign_id: str,
        task_key: str,
        gate_decision: SubmissionGateDecision,
        authorization_ref: str,
        runner_profile_ref: str,
        occurred_at: datetime,
    ) -> SubmissionSagaAdvanceResult:
        steps: tuple[tuple[SubmissionSagaStep, str, dict[str, Any]], ...] = (
            (
                SubmissionSagaStep.ADMIT,
                "admit",
                {"gate_decision_sha256": gate_decision.decision_sha256},
            ),
            (SubmissionSagaStep.STAGE_SCRIPT, "script", {}),
            (SubmissionSagaStep.UPLOAD_INPUTS, "upload", {}),
            (SubmissionSagaStep.SUBMIT, "submit", {}),
        )
        result: SubmissionSagaAdvanceResult | None = None
        for step, key, extra in steps:
            payload = sha256(f"{campaign_id}:{task_key}:{key}".encode()).hexdigest()
            request = SubmissionSagaAdvanceRequest(
                campaign_id=campaign_id,
                task_key=task_key,
                step=step,
                idempotency_key=f"{campaign_id}:{task_key}:{key}",
                occurred_at=occurred_at,
                authorization_ref=authorization_ref,
                runner_profile_ref=runner_profile_ref,
                payload_sha256=payload,
                **extra,
            )
            result = self.advance(
                request,
                gate_decision=gate_decision if step is SubmissionSagaStep.ADMIT else None,
            )
            if result.status != "committed" and result.status != "idempotent_replay":
                return result
        assert result is not None
        return result
