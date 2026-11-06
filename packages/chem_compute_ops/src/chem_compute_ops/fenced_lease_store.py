"""In-memory / fake Redis-shaped fenced lease store for current-source tests.

Real Redis transport and authorized acceptance remain TASK-0175.
"""

from __future__ import annotations

from datetime import datetime

from chem_compute_core.fenced_lease import (
    FencedLeaseAcquireRequest,
    FencedLeaseDecision,
    FencedLeaseGrant,
    FencedLeaseKey,
    FencedLeaseReleaseRequest,
    FencedLeaseRenewRequest,
    decide_acquire,
    decide_release,
    decide_renew,
)
from chem_compute_core.monitor_trend import (
    ObservationSample,
    SnapshotHistoryWindow,
    StallDecision,
    WarningNotificationReceipt,
    append_observation,
    decide_warning_notification,
    evaluate_stall,
)


class InMemoryFencedLeaseStore:
    """Process-local store that models fencing and history without Redis."""

    def __init__(self) -> None:
        self._grants: dict[tuple[str, str], FencedLeaseGrant] = {}
        self._highest: dict[tuple[str, str], int] = {}
        self._history: dict[tuple[str, str], SnapshotHistoryWindow] = {}
        self._warning_emits: dict[tuple[str, str, str], list[datetime]] = {}

    def _scope(self, key: FencedLeaseKey) -> tuple[str, str]:
        return key.campaign_id, key.task_key

    def acquire(self, request: FencedLeaseAcquireRequest) -> FencedLeaseDecision:
        scope = self._scope(request.key)
        decision = decide_acquire(
            request,
            current=self._grants.get(scope),
            highest_token=self._highest.get(scope),
        )
        if decision.grant is not None and decision.status in {"acquired", "idempotent_replay"}:
            self._grants[scope] = decision.grant
            self._highest[scope] = decision.grant.fencing_token
        return decision

    def renew(self, request: FencedLeaseRenewRequest) -> FencedLeaseDecision:
        scope = self._scope(request.key)
        decision = decide_renew(
            request,
            current=self._grants.get(scope),
            highest_token=self._highest.get(scope),
        )
        if decision.grant is not None and decision.status == "renewed":
            self._grants[scope] = decision.grant
        return decision

    def release(self, request: FencedLeaseReleaseRequest) -> FencedLeaseDecision:
        scope = self._scope(request.key)
        decision = decide_release(
            request,
            current=self._grants.get(scope),
            highest_token=self._highest.get(scope),
        )
        if decision.grant is not None and decision.status == "released":
            self._grants[scope] = decision.grant
        return decision

    def record_observation(
        self,
        *,
        campaign_id: str,
        task_key: str,
        sample: ObservationSample,
        max_samples: int = 32,
    ) -> SnapshotHistoryWindow:
        scope = (campaign_id, task_key)
        history = self._history.get(
            scope,
            SnapshotHistoryWindow(
                campaign_id=campaign_id,
                task_key=task_key,
                max_samples=max_samples,
            ),
        )
        updated = append_observation(history, sample)
        self._history[scope] = updated
        return updated

    def evaluate_stall(
        self,
        *,
        campaign_id: str,
        task_key: str,
        threshold: int = 3,
    ) -> StallDecision:
        history = self._history.get(
            (campaign_id, task_key),
            SnapshotHistoryWindow(
                campaign_id=campaign_id,
                task_key=task_key,
                max_samples=32,
            ),
        )
        return evaluate_stall(history, threshold=threshold)

    def notify_warning(
        self,
        *,
        campaign_id: str,
        task_key: str,
        warning_code: str,
        observed_at: datetime,
        source_observation_sha256: str,
        window_seconds: int = 300,
        max_emits_in_window: int = 1,
    ) -> WarningNotificationReceipt:
        key = (campaign_id, task_key, warning_code)
        prior = tuple(self._warning_emits.get(key, ()))
        receipt = decide_warning_notification(
            campaign_id=campaign_id,
            task_key=task_key,
            warning_code=warning_code,
            observed_at=observed_at,
            source_observation_sha256=source_observation_sha256,
            prior_emits=prior,
            window_seconds=window_seconds,
            max_emits_in_window=max_emits_in_window,
        )
        if receipt.action.value == "emit":
            stamps = list(self._warning_emits.get(key, []))
            stamps.append(observed_at)
            self._warning_emits[key] = stamps
        return receipt
