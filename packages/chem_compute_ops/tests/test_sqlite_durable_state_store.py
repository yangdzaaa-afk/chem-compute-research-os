import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

import chem_compute_core as core
import chem_compute_ops as ops

NOW = datetime(2026, 7, 27, 12, 0, tzinfo=UTC)


def test_read_only_and_existing_modes_do_not_initialize_or_create(tmp_path):
    path = tmp_path / "data ?# unicode汉" / "state.sqlite3"
    for kwargs in ({"read_only": True}, {"initialize": False}):
        with pytest.raises(ValueError):
            ops.SqliteDurableStateStore(database_path=path, **kwargs)
        assert not path.parent.exists()
    writable = ops.SqliteDurableStateStore(database_path=path)
    original = writable.compare_and_set(_write_request(expected_revision=0, state="original"))
    before = path.read_bytes()
    reader = ops.SqliteDurableStateStore(database_path=path, read_only=True)
    assert reader.read(_key()) == original.record
    with pytest.raises(ValueError, match="read-only"):
        reader.compare_and_set(_write_request(expected_revision=1, state="changed"))
    assert path.read_bytes() == before
    existing = ops.SqliteDurableStateStore(database_path=path, initialize=False)
    assert path.read_bytes() == before
    assert (
        existing.compare_and_set(
            _write_request(expected_revision=1, state="updated")
        ).record.revision
        == 2
    )


def _key():
    return core.DurableStateKey(scope="vasp_submission", entity_id="a" * 64)


def _write_request(*, expected_revision: int, state: str, seconds: int = 0):
    return core.DurableStateWriteRequest(
        key=_key(),
        schema_ref="chem_compute_vasp.submission_checkpoint.v1",
        expected_revision=expected_revision,
        payload={"state": state, "task_key": "task.vasp.fixture"},
        recorded_at=NOW + timedelta(seconds=seconds),
    )


def test_sqlite_durable_state_store_replays_across_instances_and_rejects_conflict(
    tmp_path,
) -> None:
    store_type = getattr(ops, "SqliteDurableStateStore", None)
    assert store_type is not None
    database_path = (tmp_path / "authority" / "submission.sqlite3").absolute()
    first_store = store_type(database_path=database_path)

    created = first_store.compare_and_set(_write_request(expected_revision=0, state="submitting"))

    assert created.status is core.DurableStateWriteStatus.CREATED
    assert created.record is not None
    assert created.record.revision == 1

    reconstructed_store = store_type(database_path=database_path)
    assert reconstructed_store.read(_key()) == created.record

    replay = reconstructed_store.compare_and_set(
        _write_request(expected_revision=0, state="submitting")
    )
    assert replay.status is core.DurableStateWriteStatus.IDEMPOTENT_REPLAY
    assert replay.record == created.record

    updated = reconstructed_store.compare_and_set(
        _write_request(expected_revision=1, state="evidence_recorded", seconds=1)
    )
    assert updated.status is core.DurableStateWriteStatus.UPDATED
    assert updated.record is not None
    assert updated.record.revision == 2

    conflict = first_store.compare_and_set(
        _write_request(expected_revision=1, state="different_terminal", seconds=2)
    )
    assert conflict.status is core.DurableStateWriteStatus.CONFLICT
    assert conflict.current_revision == 2
    assert conflict.record == updated.record
    assert reconstructed_store.read(_key()) == updated.record
    assert reconstructed_store.read_revision(_key(), 1) == created.record
    assert reconstructed_store.read_revision(_key(), 2) == updated.record


def test_sqlite_durable_state_store_rejects_tampered_payload(tmp_path) -> None:
    store_type = getattr(ops, "SqliteDurableStateStore", None)
    error_type = getattr(ops, "DurableStateIntegrityError", None)
    assert store_type is not None
    assert error_type is not None
    database_path = (tmp_path / "submission.sqlite3").absolute()
    store = store_type(database_path=database_path)
    store.compare_and_set(_write_request(expected_revision=0, state="submitting"))

    with sqlite3.connect(database_path) as connection, connection:
        connection.execute(
            "update durable_state_records set payload_json = ?",
            (json.dumps({"state": "tampered"}),),
        )

    with pytest.raises(error_type, match="integrity"):
        store.read(_key())


def test_sqlite_durable_state_store_is_exported() -> None:
    assert ops.SqliteDurableStateStore is not None
    assert ops.DurableStateIntegrityError is not None


def test_sqlite_durable_state_store_reads_bounded_current_scope(tmp_path) -> None:
    store = ops.SqliteDurableStateStore(database_path=(tmp_path / "scope.sqlite3").absolute())
    for entity_id, state in (
        ("project:a", "running"),
        ("project:b", "completed"),
        ("other:c", "queued"),
    ):
        key = core.DurableStateKey(scope="daily_task", entity_id=entity_id)
        store.compare_and_set(
            core.DurableStateWriteRequest(
                key=key,
                schema_ref="test.scope.v1",
                expected_revision=0,
                payload={"state": state},
                recorded_at=NOW,
            )
        )

    records = store.read_scope("daily_task", entity_prefix="project:")

    assert [record.key.entity_id for record in records] == ["project:a", "project:b"]
    assert [record.payload["state"] for record in records] == ["running", "completed"]


def test_scope_prefix_is_literal_and_truncation_is_explicit(tmp_path) -> None:
    store = ops.SqliteDurableStateStore(database_path=(tmp_path / "literal.sqlite3").absolute())
    for entity_id in ("a_b:1", "axb:2", "a_b:3"):
        store.compare_and_set(
            core.DurableStateWriteRequest(
                key=core.DurableStateKey(scope="daily", entity_id=entity_id),
                schema_ref="test.scope.v1",
                expected_revision=0,
                payload={"state": "running"},
                recorded_at=NOW,
            )
        )
    assert [r.key.entity_id for r in store.read_scope("daily", entity_prefix="a_b:")] == [
        "a_b:1",
        "a_b:3",
    ]
    with pytest.raises(ValueError, match="limit exceeded"):
        store.read_scope("daily", entity_prefix="a_b:", limit=1)


def test_scope_pages_use_stable_cursor_across_connections(tmp_path) -> None:
    path = tmp_path / "pages.sqlite3"
    writer = ops.SqliteDurableStateStore(database_path=path)
    for entity in ("a:1", "a:2", "b:3"):
        writer.compare_and_set(
            core.DurableStateWriteRequest(
                key=core.DurableStateKey(scope="daily", entity_id=entity),
                schema_ref="test.scope.v1",
                expected_revision=0,
                payload={"entity": entity},
                recorded_at=NOW,
            )
        )
    reader = ops.SqliteDurableStateStore(database_path=path, read_only=True)
    first = reader.read_scope_page("daily", limit=2)
    assert [record.key.entity_id for record in first] == ["a:1", "a:2"]
    second = reader.read_scope_page("daily", after_entity_id=first[-1].key.entity_id, limit=2)
    assert [record.key.entity_id for record in second] == ["b:3"]
    assert reader.read_scope_page("daily", after_entity_id="b:3", limit=2) == []
    assert reader.read_scope_page("other") == []
    for limit in (0, 1001, True):
        with pytest.raises(ValueError, match="page limit invalid"):
            reader.read_scope_page("daily", limit=limit)
    with pytest.raises(ValueError, match="normalized"):
        reader.read_scope_page("daily", after_entity_id="bad\n")
