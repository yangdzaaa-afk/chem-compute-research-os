"""Existing queue observations must not initialize or mutate the database."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime

import pytest
from chem_compute_core.contracts import DomainRef, RunnerQueueState
from chem_compute_core.queue_consumer import QueueTaskSpec, QueueTaskState
from chem_compute_core.sqlite_queue_consumer import SqliteQueueConsumer, SqliteQueueIntegrityError

from chem_compute_core import read_sqlite_queue_tasks


def _spec(task_id):
    return QueueTaskSpec(
        task_id=task_id,
        campaign_id="campaign.fixture",
        graph_id="graph.fixture",
        node_id=f"node.{task_id}",
        engine_family="vasp",
        runner_profile_ref="fixture.only",
        task_payload={"fixture": True},
        authorization_ref=DomainRef(ref_type="authorization", ref_id="fixture.auth"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="fixture.decision"),
        enqueued_at=datetime(2026, 10, 29, tzinfo=UTC),
    )


def _files(directory):
    return {
        str(path.relative_to(directory)): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in directory.rglob("*")
        if path.is_file()
    }


def test_reads_completed_and_ready_tasks_without_initializing_or_changing_files(
    tmp_path, monkeypatch
):
    database = tmp_path / "queue.sqlite3"
    writer = SqliteQueueConsumer(database_path=database)
    ready = writer.enqueue_task(_spec("ready"))
    writer.enqueue_task(_spec("complete"))
    writer.mark_dispatched(
        task_id="complete", run_id="fixture.run", runner_profile_ref="fixture.only"
    )
    writer.update_runner_state(task_id="complete", runner_state=RunnerQueueState.RUNNING)
    completed = writer.mark_completed(task_id="complete", evidence_refs=("fixture.evidence",))
    before = _files(tmp_path)

    def no_initialization(*args, **kwargs):
        pytest.fail("read-only access must not initialize schema")

    monkeypatch.setattr(SqliteQueueConsumer, "_initialize_schema", no_initialization)
    records = read_sqlite_queue_tasks(database_path=database, task_ids=("complete", "ready"))
    assert records == (completed, ready)
    assert records[0].produced_evidence_refs == ("fixture.evidence",)
    assert _files(tmp_path) == before


@pytest.mark.parametrize("name", ["missing.sqlite3", "missing/queue.sqlite3", ":memory:"])
def test_missing_database_never_creates_files_or_directories(tmp_path, name):
    before = _files(tmp_path)
    with pytest.raises(ValueError, match=r"existing.*file"):
        read_sqlite_queue_tasks(database_path=tmp_path / name, task_ids=("x",))
    assert _files(tmp_path) == before
    assert not (tmp_path / name).exists()
    if "/" in name:
        assert not (tmp_path / "missing").exists()


@pytest.mark.parametrize(
    "ids", [[], [""], [" "], [None], [True], ["x", "x"], "x", [str(i) for i in range(1001)]]
)
def test_invalid_task_selection_is_rejected_before_database_open(tmp_path, monkeypatch, ids):
    def no_open(*args, **kwargs):
        pytest.fail("invalid selection must fail before sqlite connection")

    monkeypatch.setattr(sqlite3, "connect", no_open)
    with pytest.raises(ValueError, match="task_ids"):
        read_sqlite_queue_tasks(database_path=tmp_path / "missing", task_ids=ids)


def test_uri_and_sql_metacharacters_are_literal(tmp_path):
    database = tmp_path / "queue #?mode=rw&x=%23 中文.sqlite3"
    task_id = "x' OR 1=1 --"
    writer = SqliteQueueConsumer(database_path=database)
    record = writer.enqueue_task(_spec(task_id))
    writer.enqueue_task(_spec("other"))
    before = _files(tmp_path)
    assert read_sqlite_queue_tasks(database_path=database, task_ids=[task_id]) == (record,)
    with pytest.raises(ValueError, match="not found"):
        read_sqlite_queue_tasks(database_path=database, task_ids=["absent"])
    assert _files(tmp_path) == before


def test_database_removed_between_precheck_and_connect_is_not_recreated(tmp_path, monkeypatch):
    database = tmp_path / "queue.sqlite3"
    SqliteQueueConsumer(database_path=database).enqueue_task(_spec("task"))
    connect = sqlite3.connect

    def remove_then_connect(database_uri, **kwargs):
        database.rename(tmp_path / "moved.sqlite3")
        return connect(database_uri, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", remove_then_connect)
    with pytest.raises(SqliteQueueIntegrityError, match="read-only snapshot"):
        read_sqlite_queue_tasks(database_path=database, task_ids=["task"])
    assert not database.exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["moved.sqlite3"]


@pytest.mark.parametrize(
    "damage",
    ["digest", "schema", "identity", "terminal", "json", "record-version", "empty", "not-sqlite"],
)
def test_corrupt_database_or_record_fails_closed_without_mutation(tmp_path, damage):
    database = tmp_path / "queue.sqlite3"
    writer = SqliteQueueConsumer(database_path=database)
    writer.enqueue_task(_spec("task"))
    with sqlite3.connect(database) as connection:
        if damage == "digest":
            connection.execute("UPDATE queue_tasks SET record_sha256 = 'bad'")
        elif damage == "schema":
            connection.execute(
                "UPDATE queue_meta SET value = 'future' WHERE key = 'schema_version'"
            )
        elif damage in {"identity", "terminal", "json", "record-version"}:
            payload = json.loads(
                connection.execute("SELECT record_json FROM queue_tasks").fetchone()[0]
            )
            if damage == "identity":
                payload["spec"]["task_id"] = "other"
            elif damage == "terminal":
                payload["state"] = "completed"
            elif damage == "record-version":
                payload["contract_version"] = "future"
            serialized = "{broken" if damage == "json" else json.dumps(payload)
            connection.execute(
                "UPDATE queue_tasks SET record_json = ?, record_sha256 = ?",
                (serialized, hashlib.sha256(serialized.encode()).hexdigest()),
            )
    if damage in {"empty", "not-sqlite"}:
        database.write_bytes(b"" if damage == "empty" else b"not sqlite")
    before = _files(tmp_path)
    with pytest.raises(SqliteQueueIntegrityError):
        read_sqlite_queue_tasks(database_path=database, task_ids=["task"])
    assert _files(tmp_path) == before


def test_connection_is_readonly_and_query_only_with_explicit_transaction(tmp_path, monkeypatch):
    database = tmp_path / "queue.sqlite3"
    SqliteQueueConsumer(database_path=database).enqueue_task(_spec("task"))
    connect = sqlite3.connect
    statements = []

    def inspect_connection(database_uri, **kwargs):
        assert database_uri.endswith("?mode=ro")
        assert kwargs["uri"] is True
        connection = connect(database_uri, **kwargs)
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            connection.execute("CREATE TABLE forbidden (id TEXT)")
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(sqlite3, "connect", inspect_connection)
    read_sqlite_queue_tasks(database_path=database, task_ids=["task"])
    assert statements[0].upper() == "PRAGMA QUERY_ONLY = ON"
    assert statements[1].upper() == "BEGIN"


def test_batch_observes_one_transaction_even_when_writer_commits_between_rows(
    tmp_path, monkeypatch
):
    import chem_compute_core.sqlite_queue_consumer as module

    database = tmp_path / "queue.sqlite3"
    writer = SqliteQueueConsumer(database_path=database)
    first = writer.enqueue_task(_spec("first"))
    second = writer.enqueue_task(_spec("second"))
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
    decoder = module._record_from_row
    changed = []

    def interleaved_decoder(row):
        record = decoder(row)
        if not changed:
            changed.append(True)
            writer.cancel_task("second")
        return record

    monkeypatch.setattr(module, "_record_from_row", interleaved_decoder)
    assert read_sqlite_queue_tasks(database_path=database, task_ids=["first", "second"]) == (
        first,
        second,
    )
    assert writer.get_task("second").state == QueueTaskState.CANCELLED
