from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import chem_compute_ops.redis_fenced_lease as redis_store_module
from chem_compute_core.monitor_trend import ObservationSample, WarningAction
from chem_compute_ops.redis_fenced_lease import RedisFencedLeaseStore

NOW = datetime(2026, 7, 21, 18, 0, tzinfo=UTC)


class _WatchConflict(Exception):
    pass


class _Pipeline:
    def __init__(self, client: _AtomicListRedis) -> None:
        self._client = client
        self._watched: dict[str, int] = {}
        self._commands: list[tuple[str, tuple[Any, ...]]] = []

    def __enter__(self) -> _Pipeline:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def watch(self, *keys: str) -> None:
        self._watched = {key: self._client.versions.get(key, 0) for key in keys}

    def unwatch(self) -> None:
        self._watched = {}

    def multi(self) -> None:
        return None

    def lrange(self, key: str, start: int, end: int) -> list[str]:
        return self._client.lrange(key, start, end)

    def delete(self, key: str) -> _Pipeline:
        self._commands.append(("delete", (key,)))
        return self

    def rpush(self, key: str, value: str) -> _Pipeline:
        self._commands.append(("rpush", (key, value)))
        return self

    def ltrim(self, key: str, start: int, end: int) -> _Pipeline:
        self._commands.append(("ltrim", (key, start, end)))
        return self

    def expire(self, key: str, seconds: int) -> _Pipeline:
        self._commands.append(("expire", (key, seconds)))
        return self

    def execute(self) -> list[object]:
        if self._client.inject_once is not None:
            injection = self._client.inject_once
            self._client.inject_once = None
            injection()
            raise _WatchConflict
        if any(
            self._client.versions.get(key, 0) != version for key, version in self._watched.items()
        ):
            raise _WatchConflict
        for command, args in self._commands:
            if command == "delete":
                self._client.data.pop(args[0], None)
            elif command == "rpush":
                self._client.data.setdefault(args[0], []).append(args[1])
            elif command == "ltrim":
                key, start, end = args
                values = self._client.data.get(key, [])
                self._client.data[key] = values[start:] if end == -1 else values[start : end + 1]
            elif command == "expire":
                pass
        for key in self._watched:
            self._client.versions[key] = self._client.versions.get(key, 0) + 1
        return [True] * len(self._commands)


class _AtomicListRedis:
    def __init__(self) -> None:
        self.data: dict[str, list[str]] = {}
        self.versions: dict[str, int] = {}
        self.inject_once: Callable[[], None] | None = None

    def pipeline(self) -> _Pipeline:
        return _Pipeline(self)

    def lrange(self, key: str, start: int, end: int) -> list[str]:
        values = self.data.get(key, [])
        return list(values[start:] if end == -1 else values[start : end + 1])


def _sample(second: int, marker: str) -> ObservationSample:
    return ObservationSample(
        observed_at=NOW + timedelta(seconds=second),
        observation_sha256=marker * 64,
        progress_marker=f"step-{second}",
    )


def test_redis_scope_keys_are_injective() -> None:
    store = RedisFencedLeaseStore(client=_AtomicListRedis(), key_prefix="task-0188")

    assert store._grant_key("a:b", "c") != store._grant_key("a", "b:c")
    assert store._history_key("a:b", "c") != store._history_key("a", "b:c")
    assert store._warning_key("a:b", "c", "d") != store._warning_key("a", "b:c", "d")


def test_record_observation_retries_watched_transaction_without_losing_sample(
    monkeypatch: Any,
) -> None:
    client = _AtomicListRedis()
    store = RedisFencedLeaseStore(client=client, key_prefix="task-0188", max_history_samples=4)
    key = store._history_key("campaign.a", "task.1")
    client.data[key] = [json.dumps(_sample(0, "a").model_dump(mode="json"))]

    def inject_concurrent_sample() -> None:
        client.data[key].append(json.dumps(_sample(1, "b").model_dump(mode="json")))
        client.versions[key] = client.versions.get(key, 0) + 1

    client.inject_once = inject_concurrent_sample
    monkeypatch.setattr(
        redis_store_module,
        "_is_watch_error",
        lambda exc: isinstance(exc, _WatchConflict),
    )

    history = store.record_observation(
        campaign_id="campaign.a",
        task_key="task.1",
        sample=_sample(2, "c"),
    )

    assert [sample.progress_marker for sample in history.samples] == ["step-0", "step-1", "step-2"]


def test_notify_warning_retries_watched_transaction_and_has_one_winner(
    monkeypatch: Any,
) -> None:
    client = _AtomicListRedis()
    store = RedisFencedLeaseStore(client=client, key_prefix="task-0188")
    key = store._warning_key("campaign.a", "task.1", "OMP_WARN")

    def inject_concurrent_emit() -> None:
        client.data[key] = [NOW.isoformat()]
        client.versions[key] = client.versions.get(key, 0) + 1

    client.inject_once = inject_concurrent_emit
    monkeypatch.setattr(
        redis_store_module,
        "_is_watch_error",
        lambda exc: isinstance(exc, _WatchConflict),
    )

    receipt = store.notify_warning(
        campaign_id="campaign.a",
        task_key="task.1",
        warning_code="OMP_WARN",
        observed_at=NOW + timedelta(seconds=1),
        source_observation_sha256="d" * 64,
        window_seconds=300,
        max_emits_in_window=1,
    )

    assert receipt.action is WarningAction.RATE_LIMITED
    assert client.data[key] == [NOW.isoformat()]
