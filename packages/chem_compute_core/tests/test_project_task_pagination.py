from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime

import pytest
from chem_compute_core.durable_state import DurableStateKey, DurableStateRecord

pytest_plugins = ["test_daily_project_flow"]


def test_large_project_task_pages_filter_before_loading_records(project, monkeypatch):
    from project_host import project_task_tools
    from project_tasks import _task_authority_key, _task_authority_store

    from chem_compute_ops import sqlite_durable_state_store as storage

    _, args, _ = project
    store = _task_authority_store(args)
    prefix = _task_authority_key(args).entity_id.rsplit(":", 1)[0] + ":"
    recorded_at = datetime(2026, 12, 4, tzinfo=UTC)
    rows = []
    for project_prefix, engine in ((prefix, "vasp"), (prefix, "ml"), ("other:", "vasp")):
        for index in range(1001):
            task_id = f"{engine}-{index:04d}"
            payload = {
                "task_id": task_id, "engine": engine,
                "record": {"task_id": task_id, "recorded_at_ns": index,
                           "context": {"engine": engine}, "status": "running", "job_ids": []},
            }
            record = DurableStateRecord.issue(
                key=DurableStateKey(scope="daily_task", entity_id=project_prefix + task_id),
                schema_ref="chem_compute.daily-task-authority.v1", revision=1,
                payload=payload, recorded_at=recorded_at,
            )
            rows.append((record.key.scope, record.key.entity_id, record.schema_ref,
                         record.revision, json.dumps(payload), record.payload_sha256,
                         record.recorded_at.isoformat()))
    with sqlite3.connect(store.database_path) as connection:
        connection.executemany("insert into durable_state_records values (?, ?, ?, ?, ?, ?, ?)", rows)

    loaded = []
    original = storage._record_from_row

    def observed(row, **kwargs):
        loaded.append(row[1])
        return original(row, **kwargs)

    monkeypatch.setattr(storage, "_record_from_row", observed)
    monkeypatch.setattr(storage.SqliteDurableStateStore, "read_scope",
                        lambda *_a, **_k: pytest.fail("small page must not load the full scope"))
    tool = next(tool for tool in project_task_tools(lambda **_: pytest.fail("no remote call"))
                if tool.name == "chem_compute_project_tasks")
    assert "cursor" in tool.input_schema["properties"]
    query = {"project_root": args["project_root"], "engine": "vasp", "limit": 3}
    first = tool.handler(query)
    assert first["status"] == "ok", first
    assert first["total"] == 1001 and first["has_more"] and first["next_cursor"]
    assert [task["task_id"] for task in first["tasks"]] == ["vasp-1000", "vasp-0999", "vasp-0998"]
    assert len(loaded) == 4
    assert all(identifier.startswith(prefix + "vasp-") for identifier in loaded)
    bad_scope = tool.handler({**query, "engine": "ml", "cursor": first["next_cursor"]})
    assert bad_scope["blockers"] == ["task_cursor_invalid_or_scope_mismatch"]
    second = tool.handler({**query, "cursor": first["next_cursor"]})
    assert [task["task_id"] for task in second["tasks"]] == ["vasp-0997", "vasp-0996", "vasp-0995"]
    seen = {task["task_id"] for task in [*first["tasks"], *second["tasks"]]}
    cursor = second["next_cursor"]
    while cursor:
        page = tool.handler({**query, "limit": 100, "cursor": cursor})
        assert page["status"] == "ok", page
        task_ids = {task["task_id"] for task in page["tasks"]}
        assert not seen.intersection(task_ids)
        seen.update(task_ids)
        cursor = page["next_cursor"]
    assert len(seen) == 1001
    assert page["has_more"] is False
    assert page["total"] == 1001


@pytest.mark.parametrize("cursor", ["garbage", "[]", "e30=", "W10=", "bnVsbA=="])
def test_task_pages_reject_invalid_cursor(project, cursor):
    from project_host import project_task_tools
    from project_tasks import save_task_event

    _, args, _ = project
    save_task_event(args, action="status", result={"status": "running"})
    tool = next(tool for tool in project_task_tools(lambda **_: None)
                if tool.name == "chem_compute_project_tasks")
    result = tool.handler({"project_root": args["project_root"], "cursor": cursor})
    assert result["blockers"] == ["task_cursor_invalid_or_scope_mismatch"]


def test_empty_authority_index_preserves_legacy_file_listing(project):
    from project_host import project_task_tools
    from project_tasks import _task_authority_store, task_directory

    _, args, _ = project
    _task_authority_store(args)
    directory, root = task_directory(args)
    directory.mkdir(parents=True)
    record = {"task_id": args["task_id"], "project_root": str(root),
              "event_id": "a" * 32, "recorded_at_ns": 1,
              "context": {"engine": "vasp"}, "action": "status", "status": "running", "job_ids": []}
    (directory / f"{1:020d}-{'a' * 32}.json").write_text(json.dumps(record))
    tool = next(tool for tool in project_task_tools(lambda **_: None)
                if tool.name == "chem_compute_project_tasks")
    result = tool.handler({"project_root": args["project_root"], "engine": "vasp", "limit": 3})
    assert result["status"] == "ok", result
    assert [task["task_id"] for task in result["tasks"]] == [args["task_id"]]
