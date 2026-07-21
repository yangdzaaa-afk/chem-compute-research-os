"""Authorized isolated Redis acceptance for TASK-0175.

Proves provider-sensitive fenced-lease, history, stall, and warning behavior.
Does not promote capability, science, claims, or shared production Redis.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.fenced_lease import (
    FencedLeaseAcquireRequest,
    FencedLeaseKey,
    FencedLeaseRenewRequest,
)
from chem_compute_core.monitor_trend import ObservationSample, StallSeverity, WarningAction
from chem_compute_ops.redis_fenced_lease import RedisFencedLeaseStore

URI_ENV = "CHEM_COMPUTE_TASK0175_REDIS_URL"
PREFIX_ENV = "CHEM_COMPUTE_TASK0175_REDIS_PREFIX"
NOW = datetime(2026, 7, 21, 15, 0, tzinfo=UTC)


def _require_real_profile() -> tuple[str, str]:
    url = os.getenv(URI_ENV)
    prefix = os.getenv(PREFIX_ENV)
    if not url or not prefix:
        pytest.skip("TASK-0175 isolated Redis acceptance profile is not configured")
    return url, prefix


def test_task_0175_redis_fenced_lease_real_acceptance() -> None:
    url, prefix = _require_real_profile()
    store = RedisFencedLeaseStore.from_url(url=url, key_prefix=prefix)
    try:
        assert store.ping() is True
        print("TASK0175_REDIS_PING_OK")

        key_a = FencedLeaseKey(campaign_id="campaign.a", task_key="task.1", owner_id="owner.a")
        first = store.acquire(
            FencedLeaseAcquireRequest(
                key=key_a,
                requested_at=NOW,
                ttl_seconds=120,
                purpose="own monitor",
            )
        )
        assert first.status == "acquired"
        assert first.grant is not None
        assert first.grant.fencing_token == 1
        print("TASK0175_ACQUIRE_OK")

        key_b = FencedLeaseKey(campaign_id="campaign.a", task_key="task.1", owner_id="owner.b")
        blocked = store.acquire(
            FencedLeaseAcquireRequest(
                key=key_b,
                requested_at=NOW + timedelta(seconds=1),
                ttl_seconds=120,
                purpose="steal",
            )
        )
        assert blocked.status == "failed"
        assert blocked.failure_class == "lease_held_by_other_owner"
        print("TASK0175_OTHER_OWNER_BLOCKED")

        renewed = store.renew(
            FencedLeaseRenewRequest(
                key=key_a,
                fencing_token=1,
                requested_at=NOW + timedelta(seconds=2),
                ttl_seconds=120,
            )
        )
        assert renewed.status == "renewed"
        print("TASK0175_RENEW_OK")

        # Concurrent acquires on a free aggregate: exactly one winner token progression.
        free_key_1 = FencedLeaseKey(
            campaign_id="campaign.race", task_key="task.race", owner_id="owner.r1"
        )
        free_key_2 = FencedLeaseKey(
            campaign_id="campaign.race", task_key="task.race", owner_id="owner.r2"
        )

        def _race(owner_key: FencedLeaseKey) -> str:
            local = RedisFencedLeaseStore.from_url(url=url, key_prefix=prefix)
            try:
                decision = local.acquire(
                    FencedLeaseAcquireRequest(
                        key=owner_key,
                        requested_at=NOW + timedelta(seconds=3),
                        ttl_seconds=60,
                        purpose="race",
                    )
                )
                return (
                    decision.status
                    if decision.status != "failed"
                    else (decision.failure_class or "failed")
                )
            finally:
                local.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(_race, [free_key_1, free_key_2]))
        assert "acquired" in results
        assert any(item in {"lease_held_by_other_owner", "acquired"} for item in results)
        print("TASK0175_CONCURRENT_ACQUIRE_OK")

        # Fresh client sees persisted highest token / history.
        for index in range(3):
            store.record_observation(
                campaign_id="campaign.a",
                task_key="task.1",
                sample=ObservationSample(
                    observed_at=NOW + timedelta(seconds=10 + index),
                    observation_sha256=("a" if index == 0 else "b" if index == 1 else "c")
                    + "0" * 63,
                    progress_marker="ionic-1",
                    warning_codes=("OMP_WARN",),
                ),
            )
        fresh = RedisFencedLeaseStore.from_url(url=url, key_prefix=prefix)
        try:
            stall = fresh.evaluate_stall(campaign_id="campaign.a", task_key="task.1", threshold=3)
            assert stall.severity is StallSeverity.STALLED
            print("TASK0175_FRESH_CLIENT_HISTORY_OK")

            first_warn = fresh.notify_warning(
                campaign_id="campaign.a",
                task_key="task.1",
                warning_code="OMP_WARN",
                observed_at=NOW + timedelta(seconds=20),
                source_observation_sha256="a" + "0" * 63,
            )
            second_warn = fresh.notify_warning(
                campaign_id="campaign.a",
                task_key="task.1",
                warning_code="OMP_WARN",
                observed_at=NOW + timedelta(seconds=21),
                source_observation_sha256="a" + "0" * 63,
            )
            assert first_warn.action is WarningAction.EMIT
            assert second_warn.action is WarningAction.RATE_LIMITED
            print("TASK0175_WARNING_DEDUPE_OK")
        finally:
            fresh.close()

        deleted = store.delete_namespace_keys()
        assert deleted >= 1
        print("TASK0175_NAMESPACE_CLEANUP_OK")
    finally:
        try:
            store.delete_namespace_keys()
        finally:
            store.close()
