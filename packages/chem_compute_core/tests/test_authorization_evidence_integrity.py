from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
AUTH_ROOT = REPO_ROOT / "examples" / "compute_authorizations"


def _events(filename: str) -> list[dict[str, object]]:
    return [
        json.loads(line)
        for line in (AUTH_ROOT / filename).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _correction(events: list[dict[str, object]], classification: str) -> dict[str, object]:
    return next(
        event
        for event in events
        if event.get("event") == "evidence_correction"
        and event.get("classification") == classification
    )


def test_task_0183_invalid_authorization_timeline_is_explicitly_preserved() -> None:
    events = _events("auth.task-0183-vasp-minimal-si-20260721-v1.execution.jsonl")

    correction = _correction(events, "invalid_authorization_timeline")
    assert correction["task_id"] == "TASK-0183"
    assert correction["authorization_created_at"] > correction["side_effect_started_at"]
    assert correction["invalidates"] == ["TEST-0737", "TASK-0183"]


def test_task_0187_pre_ticket_side_effect_is_explicitly_preserved() -> None:
    events = _events("auth.task-0187-product-runner-marker-20260721-v1.execution.jsonl")

    correction = _correction(events, "invalid_pre_ticket_remote_side_effect")
    assert correction["task_id"] == "TASK-0187"
    assert correction["started_at"] == "not_evidenced"
    assert correction["finished_at"] == "not_evidenced"
    assert correction["invalidates"] == ["TEST-0741", "TASK-0187"]


def test_invalidated_tasks_are_not_registered_completed() -> None:
    registry = (REPO_ROOT / "docs" / "execution" / "TASK_REGISTRY.md").read_text(encoding="utf-8")

    for task_id in ("TASK-0183", "TASK-0185", "TASK-0186", "TASK-0187"):
        row = next(line for line in registry.splitlines() if line.startswith(f"| {task_id} |"))
        assert "| blocked |" in row

    task_0175 = next(line for line in registry.splitlines() if line.startswith("| TASK-0175 |"))
    task_0184 = next(line for line in registry.splitlines() if line.startswith("| TASK-0184 |"))
    assert "Historical run completed" in task_0175
    assert "fresh authorized v2 acceptance is required" in task_0175
    assert "invalidates TASK-0184-002" in task_0184

    compute_registry = (REPO_ROOT / "docs" / "execution" / "COMPUTE_RUN_REGISTRY.md").read_text(
        encoding="utf-8"
    )
    redis_run = next(
        line
        for line in compute_registry.splitlines()
        if line.startswith("| run.task-0175.redis-fenced-lease")
    )
    assert "completed_observation_invalid_for_v2_acceptance" in redis_run
