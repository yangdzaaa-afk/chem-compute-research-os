"""PostgreSQL durable state store: same contract as the SQLite store.

Runs only when CHEM_COMPUTE_TEST_DURABLE_STATE_DSN points at a credential-free
postgresql:// DSN (password via PGPASSFILE). Each test uses a fresh schema.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest
from chem_compute_ops.postgresql_durable_state_store import (
    PostgresqlDurableStateStore,
    validate_durable_state_dsn,
)
from chem_compute_ops.sqlite_durable_state_store import DurableStateIntegrityError

DSN = os.environ.get("CHEM_COMPUTE_TEST_DURABLE_STATE_DSN", "").strip()


def test_dsn_with_embedded_password_is_rejected() -> None:
    with pytest.raises(ValueError, match="must_not_embed_password"):
        validate_durable_state_dsn("postgresql://u:secret@localhost:5432/db")
    with pytest.raises(ValueError, match="must_not_embed_password"):
        validate_durable_state_dsn("postgresql://u@localhost:5432/db?password=x")
    with pytest.raises(ValueError, match="dsn_invalid"):
        validate_durable_state_dsn("mysql://u@localhost/db")


def test_invalid_schema_name_is_rejected() -> None:
    with pytest.raises(ValueError, match="schema_invalid"):
        PostgresqlDurableStateStore(dsn="postgresql://u@localhost/db", schema="bad;drop")


@pytest.fixture
def store():
    if not DSN:
        pytest.skip("CHEM_COMPUTE_TEST_DURABLE_STATE_DSN not configured")
    schema = "test_durable_" + uuid.uuid4().hex[:12]
    created = PostgresqlDurableStateStore(dsn=DSN, schema=schema)
    yield created
    import psycopg

    with psycopg.connect(DSN, connect_timeout=10) as connection:
        connection.execute(f"drop schema if exists {schema} cascade")


def _request(key, revision, payload):
    return DurableStateWriteRequest(
        key=key,
        schema_ref="test.v1",
        expected_revision=revision,
        payload=payload,
        recorded_at=datetime.now(UTC),
    )


def test_compare_and_set_lifecycle(store) -> None:
    key = DurableStateKey(scope="daily", entity_id="project:task-1")
    assert store.compare_and_set(_request(key, 0, {"a": 1})).status.value == "created"
    assert store.compare_and_set(_request(key, 1, {"a": 2})).status.value == "updated"
    stale = store.compare_and_set(_request(key, 0, {"a": 3}))
    assert stale.status.value == "conflict"
    assert stale.blockers == ("revision_conflict",)
    replay = store.compare_and_set(_request(key, 2, {"a": 2}))
    assert replay.status.value == "idempotent_replay"
    current = store.read(key)
    assert current is not None and current.revision == 2 and current.payload == {"a": 2}
    assert store.read_revision(key, 1).payload == {"a": 1}
    assert [r.key.entity_id for r in store.read_scope("daily", entity_prefix="project:")] == [
        "project:task-1"
    ]


def test_read_only_store_refuses_writes(store) -> None:
    key = DurableStateKey(scope="daily", entity_id="project:task-2")
    store.compare_and_set(_request(key, 0, {"a": 1}))
    reader = PostgresqlDurableStateStore(dsn=DSN, schema=store.schema, read_only=True)
    assert reader.read(key).payload == {"a": 1}
    with pytest.raises(DurableStateIntegrityError):
        reader.compare_and_set(_request(key, 1, {"a": 2}))


def test_scope_limit_is_bounded(store) -> None:
    for index in range(3):
        key = DurableStateKey(scope="bounded", entity_id=f"p:{index}")
        store.compare_and_set(_request(key, 0, {"i": index}))
    with pytest.raises(ValueError, match="limit exceeded"):
        store.read_scope("bounded", limit=2)


def test_scope_pages_use_stable_cursor_across_connections(store) -> None:
    for entity in ("a:1", "a:2", "b:3"):
        store.compare_and_set(
            _request(DurableStateKey(scope="pages", entity_id=entity), 0, {"entity": entity})
        )
    reader = PostgresqlDurableStateStore(dsn=DSN, schema=store.schema, read_only=True)
    first = reader.read_scope_page("pages", limit=2)
    assert [record.key.entity_id for record in first] == ["a:1", "a:2"]
    second = reader.read_scope_page("pages", after_entity_id=first[-1].key.entity_id, limit=2)
    assert [record.key.entity_id for record in second] == ["b:3"]
    assert reader.read_scope_page("pages", after_entity_id="b:3", limit=2) == []
    assert reader.read_scope_page("other") == []
    for limit in (0, 1001, True):
        with pytest.raises(ValueError, match="page limit invalid"):
            reader.read_scope_page("pages", limit=limit)
    with pytest.raises(ValueError, match="normalized"):
        reader.read_scope_page("pages", after_entity_id="bad\n")


def test_recent_pages_filter_before_limit_and_keep_timestamp_ties(store) -> None:
    for entity, engine in (("a:1", "vasp"), ("a:2", "ml"), ("a:3", "vasp"), ("b:4", "vasp")):
        request = _request(DurableStateKey(scope="recent", entity_id=entity), 0, {"engine": engine})
        request = request.model_copy(update={"recorded_at": datetime(2026, 12, 4, tzinfo=UTC)})
        store.compare_and_set(request)
    reader = PostgresqlDurableStateStore(dsn=DSN, schema=store.schema, read_only=True)
    first, total = reader.read_scope_recent_page("recent", entity_prefix="a:", payload_equals={"engine": "vasp"}, limit=1)
    assert total == 2 and [record.key.entity_id for record in first] == ["a:3"]
    second, total = reader.read_scope_recent_page(
        "recent", entity_prefix="a:", payload_equals={"engine": "vasp"},
        before=(first[-1].recorded_at.isoformat(), first[-1].key.entity_id), limit=1,
    )
    assert total == 2 and [record.key.entity_id for record in second] == ["a:1"]
