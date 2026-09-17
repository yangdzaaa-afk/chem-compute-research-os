"""Authorized Redis-backed fenced lease and monitor-trend store.

Uses official redis-py against an exact loopback profile. Scientific success,
claim release, scheduler submission, and capability promotion remain forbidden.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from chem_compute_core.fenced_lease import (
    FencedLeaseAcquireRequest,
    FencedLeaseDecision,
    FencedLeaseGrant,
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

try:
    import redis
except ImportError:  # pragma: no cover - dependency gate
    redis = None  # type: ignore[assignment]


class RedisFencedLeaseStore:
    """Redis persistence for core fenced-lease and trend decisions."""

    def __init__(
        self,
        *,
        client: Any,
        key_prefix: str,
        max_history_samples: int = 32,
    ) -> None:
        if not key_prefix or not str(key_prefix).strip():
            raise ValueError("key_prefix is required")
        self._client = client
        self._prefix = key_prefix.rstrip(":")
        self._max_history = max_history_samples

    @classmethod
    def from_url(
        cls,
        *,
        url: str,
        key_prefix: str,
        socket_timeout: float = 5.0,
        max_history_samples: int = 32,
    ) -> RedisFencedLeaseStore:
        if redis is None:
            raise RuntimeError("redis package is not installed")
        client = redis.Redis.from_url(
            url,
            decode_responses=True,
            socket_timeout=socket_timeout,
            socket_connect_timeout=socket_timeout,
        )
        return cls(
            client=client,
            key_prefix=key_prefix,
            max_history_samples=max_history_samples,
        )

    def ping(self) -> bool:
        return bool(self._client.ping())

    def _scope(self, campaign_id: str, task_key: str) -> str:
        return f"{_key_segment(campaign_id)}:{_key_segment(task_key)}"

    def _grant_key(self, campaign_id: str, task_key: str) -> str:
        return f"{self._prefix}:lease:{self._scope(campaign_id, task_key)}"

    def _highest_key(self, campaign_id: str, task_key: str) -> str:
        return f"{self._prefix}:highest:{self._scope(campaign_id, task_key)}"

    def _history_key(self, campaign_id: str, task_key: str) -> str:
        return f"{self._prefix}:history:{self._scope(campaign_id, task_key)}"

    def _warning_key(self, campaign_id: str, task_key: str, warning_code: str) -> str:
        return (
            f"{self._prefix}:warn:{self._scope(campaign_id, task_key)}:{_key_segment(warning_code)}"
        )

    def _load_grant(self, campaign_id: str, task_key: str) -> FencedLeaseGrant | None:
        raw = self._client.get(self._grant_key(campaign_id, task_key))
        if not raw:
            return None
        return FencedLeaseGrant.model_validate(json.loads(raw))

    def _load_highest(self, campaign_id: str, task_key: str) -> int | None:
        raw = self._client.get(self._highest_key(campaign_id, task_key))
        if raw is None:
            return None
        return int(raw)

    def _store_grant(self, grant: FencedLeaseGrant) -> None:
        key = self._grant_key(grant.key.campaign_id, grant.key.task_key)
        payload = json.dumps(grant.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        ttl = max(1, int((grant.expires_at - datetime.now(UTC)).total_seconds()))
        pipe = self._client.pipeline()
        pipe.set(key, payload, ex=ttl)
        pipe.set(self._highest_key(grant.key.campaign_id, grant.key.task_key), grant.fencing_token)
        pipe.execute()

    def acquire(self, request: FencedLeaseAcquireRequest) -> FencedLeaseDecision:
        campaign_id = request.key.campaign_id
        task_key = request.key.task_key
        grant_key = self._grant_key(campaign_id, task_key)
        highest_key = self._highest_key(campaign_id, task_key)
        with self._client.pipeline() as pipe:
            while True:
                try:
                    pipe.watch(grant_key, highest_key)
                    current = self._load_grant(campaign_id, task_key)
                    highest = self._load_highest(campaign_id, task_key)
                    decision = decide_acquire(request, current=current, highest_token=highest)
                    if decision.grant is None or decision.status not in {
                        "acquired",
                        "idempotent_replay",
                    }:
                        pipe.unwatch()
                        return decision
                    pipe.multi()
                    payload = json.dumps(
                        decision.grant.model_dump(mode="json"),
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    ttl = max(
                        1,
                        int((decision.grant.expires_at - request.requested_at).total_seconds()),
                    )
                    pipe.set(grant_key, payload, ex=ttl)
                    pipe.set(highest_key, decision.grant.fencing_token)
                    pipe.execute()
                    return decision
                except Exception as exc:  # concurrent mutation
                    if _is_watch_error(exc):
                        continue
                    raise

    def renew(self, request: FencedLeaseRenewRequest) -> FencedLeaseDecision:
        campaign_id = request.key.campaign_id
        task_key = request.key.task_key
        grant_key = self._grant_key(campaign_id, task_key)
        highest_key = self._highest_key(campaign_id, task_key)
        with self._client.pipeline() as pipe:
            while True:
                try:
                    pipe.watch(grant_key, highest_key)
                    current = self._load_grant(campaign_id, task_key)
                    highest = self._load_highest(campaign_id, task_key)
                    decision = decide_renew(request, current=current, highest_token=highest)
                    if decision.grant is None or decision.status != "renewed":
                        pipe.unwatch()
                        return decision
                    pipe.multi()
                    payload = json.dumps(
                        decision.grant.model_dump(mode="json"),
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    ttl = max(
                        1,
                        int((decision.grant.expires_at - request.requested_at).total_seconds()),
                    )
                    pipe.set(grant_key, payload, ex=ttl)
                    pipe.execute()
                    return decision
                except Exception as exc:
                    if _is_watch_error(exc):
                        continue
                    raise

    def release(self, request: FencedLeaseReleaseRequest) -> FencedLeaseDecision:
        campaign_id = request.key.campaign_id
        task_key = request.key.task_key
        grant_key = self._grant_key(campaign_id, task_key)
        highest_key = self._highest_key(campaign_id, task_key)
        with self._client.pipeline() as pipe:
            while True:
                try:
                    pipe.watch(grant_key, highest_key)
                    current = self._load_grant(campaign_id, task_key)
                    highest = self._load_highest(campaign_id, task_key)
                    decision = decide_release(request, current=current, highest_token=highest)
                    if decision.grant is None or decision.status != "released":
                        pipe.unwatch()
                        return decision
                    pipe.multi()
                    pipe.delete(grant_key)
                    # keep highest token to fence out stale tokens after release
                    pipe.set(highest_key, decision.grant.fencing_token)
                    pipe.execute()
                    return decision
                except Exception as exc:
                    if _is_watch_error(exc):
                        continue
                    raise

    def record_observation(
        self,
        *,
        campaign_id: str,
        task_key: str,
        sample: ObservationSample,
        max_samples: int | None = None,
    ) -> SnapshotHistoryWindow:
        history_key = self._history_key(campaign_id, task_key)
        max_samples = max_samples or self._max_history
        with self._client.pipeline() as pipe:
            while True:
                try:
                    pipe.watch(history_key)
                    raw_items = pipe.lrange(history_key, 0, -1)
                    samples = tuple(
                        ObservationSample.model_validate(json.loads(item)) for item in raw_items
                    )
                    history = SnapshotHistoryWindow(
                        campaign_id=campaign_id,
                        task_key=task_key,
                        max_samples=max_samples,
                        samples=samples,
                    )
                    updated = append_observation(history, sample)
                    pipe.multi()
                    pipe.delete(history_key)
                    for item in updated.samples:
                        pipe.rpush(
                            history_key,
                            json.dumps(
                                item.model_dump(mode="json"),
                                sort_keys=True,
                                separators=(",", ":"),
                            ),
                        )
                    pipe.ltrim(history_key, -max_samples, -1)
                    pipe.execute()
                    return updated
                except Exception as exc:
                    if _is_watch_error(exc):
                        continue
                    raise

    def evaluate_stall(
        self,
        *,
        campaign_id: str,
        task_key: str,
        threshold: int = 3,
    ) -> StallDecision:
        history_key = self._history_key(campaign_id, task_key)
        raw_items = self._client.lrange(history_key, 0, -1)
        samples = tuple(ObservationSample.model_validate(json.loads(item)) for item in raw_items)
        history = SnapshotHistoryWindow(
            campaign_id=campaign_id,
            task_key=task_key,
            max_samples=max(self._max_history, len(samples) or 2),
            samples=samples,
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
        warn_key = self._warning_key(campaign_id, task_key, warning_code)
        with self._client.pipeline() as pipe:
            while True:
                try:
                    pipe.watch(warn_key)
                    raw_items = pipe.lrange(warn_key, 0, -1)
                    prior = tuple(datetime.fromisoformat(item) for item in raw_items)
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
                    if receipt.action.value != "emit":
                        pipe.unwatch()
                        return receipt
                    pipe.multi()
                    pipe.rpush(warn_key, observed_at.isoformat())
                    pipe.expire(warn_key, window_seconds)
                    pipe.execute()
                    return receipt
                except Exception as exc:
                    if _is_watch_error(exc):
                        continue
                    raise

    def delete_namespace_keys(self) -> int:
        """Delete only keys under the configured prefix. Returns deleted count."""

        pattern = f"{self._prefix}:*"
        deleted = 0
        for key in self._client.scan_iter(match=pattern, count=100):
            deleted += int(self._client.delete(key))
        return deleted

    def close(self) -> None:
        close = getattr(self._client, "close", None)
        if callable(close):
            close()


def _is_watch_error(exc: BaseException) -> bool:
    if redis is None:
        return False
    watch_error = getattr(redis, "WatchError", None)
    exceptions = getattr(redis, "exceptions", None)
    if watch_error is not None and isinstance(exc, watch_error):
        return True
    if exceptions is not None:
        candidate = getattr(exceptions, "WatchError", None)
        if candidate is not None and isinstance(exc, candidate):
            return True
    return False


def _key_segment(value: str) -> str:
    encoded = value.encode("utf-8")
    return f"{len(encoded)}:{value}"
