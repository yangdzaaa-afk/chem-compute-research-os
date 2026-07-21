from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.fenced_lease import (
    FencedLeaseAcquireRequest,
    FencedLeaseKey,
    FencedLeaseReleaseRequest,
    FencedLeaseRenewRequest,
    decide_acquire,
    decide_release,
    decide_renew,
    may_advance_with_token,
)
from chem_compute_core.monitor_trend import (
    ObservationSample,
    SnapshotHistoryWindow,
    StallSeverity,
    WarningAction,
    append_observation,
    decide_warning_notification,
    evaluate_stall,
)

NOW = datetime(2026, 7, 21, 14, 0, tzinfo=UTC)


def test_highest_fencing_token_only_may_advance() -> None:
    assert may_advance_with_token(candidate_token=1, highest_token=None) is True
    assert may_advance_with_token(candidate_token=3, highest_token=3) is True
    assert may_advance_with_token(candidate_token=2, highest_token=3) is False


def test_acquire_renew_release_and_stale_token_refusal() -> None:
    key = FencedLeaseKey(campaign_id="campaign.a", task_key="task.1", owner_id="owner.a")
    acquire = decide_acquire(
        FencedLeaseAcquireRequest(
            key=key,
            requested_at=NOW,
            ttl_seconds=60,
            purpose="monitor ownership",
        ),
        current=None,
        highest_token=None,
    )
    assert acquire.status == "acquired"
    assert acquire.grant is not None
    assert acquire.grant.fencing_token == 1

    other = FencedLeaseKey(campaign_id="campaign.a", task_key="task.1", owner_id="owner.b")
    conflict = decide_acquire(
        FencedLeaseAcquireRequest(
            key=other,
            requested_at=NOW + timedelta(seconds=1),
            ttl_seconds=60,
            purpose="steal ownership",
        ),
        current=acquire.grant,
        highest_token=1,
    )
    assert conflict.status == "failed"
    assert conflict.failure_class == "lease_held_by_other_owner"

    renewed = decide_renew(
        FencedLeaseRenewRequest(
            key=key,
            fencing_token=1,
            requested_at=NOW + timedelta(seconds=10),
            ttl_seconds=60,
        ),
        current=acquire.grant,
        highest_token=1,
    )
    assert renewed.status == "renewed"
    assert renewed.grant is not None
    assert renewed.grant.expires_at > acquire.grant.expires_at

    stale = decide_renew(
        FencedLeaseRenewRequest(
            key=key,
            fencing_token=1,
            requested_at=NOW + timedelta(seconds=11),
            ttl_seconds=60,
        ),
        current=renewed.grant,
        highest_token=2,
    )
    assert stale.status == "failed"
    assert stale.failure_class == "stale_fencing_token"

    released = decide_release(
        FencedLeaseReleaseRequest(
            key=key,
            fencing_token=1,
            requested_at=NOW + timedelta(seconds=12),
            reason="monitor complete",
        ),
        current=renewed.grant,
        highest_token=1,
    )
    assert released.status == "released"


def test_release_rejects_cross_owner_even_with_current_token() -> None:
    owner_a = FencedLeaseKey(campaign_id="campaign.a", task_key="task.1", owner_id="owner.a")
    acquired = decide_acquire(
        FencedLeaseAcquireRequest(
            key=owner_a,
            requested_at=NOW,
            ttl_seconds=60,
            purpose="monitor ownership",
        ),
        current=None,
        highest_token=None,
    )
    assert acquired.grant is not None

    decision = decide_release(
        FencedLeaseReleaseRequest(
            key=FencedLeaseKey(
                campaign_id="campaign.a",
                task_key="task.1",
                owner_id="owner.b",
            ),
            fencing_token=acquired.grant.fencing_token,
            requested_at=NOW + timedelta(seconds=1),
            reason="cross-owner release attempt",
        ),
        current=acquired.grant,
        highest_token=acquired.grant.fencing_token,
    )

    assert decision.status == "failed"
    assert decision.failure_class == "lease_key_mismatch"
    assert decision.grant is None


def test_snapshot_history_stall_and_warning_dedupe() -> None:
    history = SnapshotHistoryWindow(
        campaign_id="campaign.a",
        task_key="task.1",
        max_samples=4,
    )
    for index in range(4):
        history = append_observation(
            history,
            ObservationSample(
                observed_at=NOW + timedelta(seconds=index),
                observation_sha256="a" * 64,
                progress_marker="step-1",
                warning_codes=("OMP_WARN",),
            ),
        )
    assert len(history.samples) == 4
    stall = evaluate_stall(history, threshold=3)
    assert stall.severity is StallSeverity.STALLED
    assert stall.unchanged_progress_count == 4

    first = decide_warning_notification(
        campaign_id="campaign.a",
        task_key="task.1",
        warning_code="OMP_WARN",
        observed_at=NOW,
        source_observation_sha256="a" * 64,
        prior_emits=(),
        window_seconds=300,
        max_emits_in_window=1,
    )
    assert first.action is WarningAction.EMIT
    limited = decide_warning_notification(
        campaign_id="campaign.a",
        task_key="task.1",
        warning_code="OMP_WARN",
        observed_at=NOW + timedelta(seconds=1),
        source_observation_sha256="a" * 64,
        prior_emits=(NOW,),
        window_seconds=300,
        max_emits_in_window=1,
    )
    assert limited.action is WarningAction.RATE_LIMITED


def test_in_memory_store_serializes_ownership_and_notifications() -> None:
    from chem_compute_ops.fenced_lease_store import InMemoryFencedLeaseStore

    store = InMemoryFencedLeaseStore()
    key = FencedLeaseKey(campaign_id="campaign.a", task_key="task.1", owner_id="owner.a")
    first = store.acquire(
        FencedLeaseAcquireRequest(
            key=key,
            requested_at=NOW,
            ttl_seconds=30,
            purpose="own monitor",
        )
    )
    assert first.status == "acquired"
    second_owner = FencedLeaseKey(campaign_id="campaign.a", task_key="task.1", owner_id="owner.b")
    blocked = store.acquire(
        FencedLeaseAcquireRequest(
            key=second_owner,
            requested_at=NOW + timedelta(seconds=1),
            ttl_seconds=30,
            purpose="take over",
        )
    )
    assert blocked.failure_class == "lease_held_by_other_owner"
    store.record_observation(
        campaign_id="campaign.a",
        task_key="task.1",
        sample=ObservationSample(
            observed_at=NOW,
            observation_sha256="d" * 64,
            progress_marker="ionic-1",
            warning_codes=("KMP_WARN",),
        ),
    )
    store.record_observation(
        campaign_id="campaign.a",
        task_key="task.1",
        sample=ObservationSample(
            observed_at=NOW + timedelta(seconds=1),
            observation_sha256="e" * 64,
            progress_marker="ionic-1",
            warning_codes=("KMP_WARN",),
        ),
    )
    store.record_observation(
        campaign_id="campaign.a",
        task_key="task.1",
        sample=ObservationSample(
            observed_at=NOW + timedelta(seconds=2),
            observation_sha256="f" * 64,
            progress_marker="ionic-1",
            warning_codes=("KMP_WARN",),
        ),
    )
    stall = store.evaluate_stall(campaign_id="campaign.a", task_key="task.1", threshold=3)
    assert stall.severity is StallSeverity.STALLED
    emit = store.notify_warning(
        campaign_id="campaign.a",
        task_key="task.1",
        warning_code="KMP_WARN",
        observed_at=NOW,
        source_observation_sha256="d" * 64,
    )
    limited = store.notify_warning(
        campaign_id="campaign.a",
        task_key="task.1",
        warning_code="KMP_WARN",
        observed_at=NOW + timedelta(seconds=1),
        source_observation_sha256="d" * 64,
    )
    assert emit.action is WarningAction.EMIT
    assert limited.action is WarningAction.RATE_LIMITED


def test_history_rejects_out_of_order_samples() -> None:
    history = SnapshotHistoryWindow(
        campaign_id="campaign.a",
        task_key="task.1",
        max_samples=3,
        samples=(
            ObservationSample(
                observed_at=NOW,
                observation_sha256="b" * 64,
                progress_marker="step-1",
            ),
        ),
    )
    with pytest.raises(ValueError, match="older"):
        append_observation(
            history,
            ObservationSample(
                observed_at=NOW - timedelta(seconds=1),
                observation_sha256="c" * 64,
                progress_marker="step-0",
            ),
        )
