"""Local SQLite-backed implementation of the campaign queue consumer contract.

The adapter is intentionally scoped to one local user and one SQLite file. It
provides restart-safe task state for development and bounded reconciliation; it
does not provide shared production coordination or infer runner outcomes after
a process restart.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from chem_compute_core._queue_authorization import (
    AuthorizationTicketResolver,
    LocalOperationAuthorization,
    OperationAuthorizer,
)
from chem_compute_core.contracts import RunnerQueueState
from chem_compute_core.queue_consumer import (
    QUEUE_DISPATCH_CLAIM_CONTRACT_VERSION,
    QueueConsumerMetrics,
    QueueConsumerPort,
    QueueTaskPriority,
    QueueTaskRecord,
    QueueTaskSpec,
    QueueTaskState,
    _checked_recovery_claim,
    _require_current_attempt,
    _require_recovery_claim_match,
)
from chem_compute_core.recovery_receipts import (
    CompletionOutputReceipt,
    checked_completion_output_receipt,
    completion_receipt_blockers,
    new_queue_attempt_id,
)

SQLITE_QUEUE_SCHEMA_VERSION = "chem_compute_core.sqlite_queue_consumer.v1"


class SqliteQueueIntegrityError(ValueError):
    """Raised when durable queue metadata or a record cannot be trusted."""


def _canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _record_json(record: QueueTaskRecord) -> tuple[str, str]:
    serialized = _canonical_json(record.model_dump(mode="json"))
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return serialized, digest


def _record_from_row(row: tuple[object, ...]) -> QueueTaskRecord:
    task_id, schema_version, serialized, digest = row
    if schema_version != SQLITE_QUEUE_SCHEMA_VERSION:
        raise SqliteQueueIntegrityError("sqlite queue record schema version drift")
    if not isinstance(serialized, str) or not isinstance(digest, str):
        raise SqliteQueueIntegrityError("sqlite queue record storage type invalid")
    expected_digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    if digest != expected_digest:
        raise SqliteQueueIntegrityError("sqlite queue record digest mismatch")
    try:
        payload = json.loads(serialized)
        if not isinstance(payload, dict):
            raise ValueError("record payload must be an object")
        if payload.get("contract_version") != "chem_compute_core.queue_consumer.v1":
            raise ValueError("queue contract version drift")
        record = QueueTaskRecord.model_validate(payload)
    except (json.JSONDecodeError, TypeError, ValueError, ValidationError) as exc:
        raise SqliteQueueIntegrityError("sqlite queue record integrity check failed") from exc
    if record.spec.task_id != task_id:
        raise SqliteQueueIntegrityError("sqlite queue task identity mismatch")
    _validate_record_shape(record)
    return record


def _validate_record_shape(record: QueueTaskRecord) -> None:
    if (record.dispatch_claim_id is None) != (record.dispatch_claimed_at is None):
        raise SqliteQueueIntegrityError("queue dispatch claim fields are incomplete")
    if record.dispatch_claim_id is not None and (
        record.dispatch_claim_contract_version != QUEUE_DISPATCH_CLAIM_CONTRACT_VERSION
    ):
        raise SqliteQueueIntegrityError("queue dispatch claim contract version drift")
    if record.state in {QueueTaskState.DISPATCHED, QueueTaskState.RUNNING} and (
        not record.run_id or record.dispatched_at is None
    ):
        raise SqliteQueueIntegrityError("active queue task is missing dispatch identity")
    if (
        record.state
        in {
            QueueTaskState.COMPLETED,
            QueueTaskState.FAILED,
            QueueTaskState.CANCELLED,
        }
        and record.completed_at is None
    ):
        raise SqliteQueueIntegrityError("terminal queue task is missing completion time")


class SqliteQueueConsumer(QueueConsumerPort):
    """Thread-safe, restart-safe local queue consumer backed by SQLite."""

    def __init__(
        self,
        *,
        database_path: str | Path,
        skip_authorization: bool = True,
        authorization_ticket_resolver: AuthorizationTicketResolver | None = None,
        target_environment: str = "development",
        operation_authorizer: OperationAuthorizer | None = None,
    ) -> None:
        # Validate trusted application configuration before creating the database.
        self._authorization = LocalOperationAuthorization(
            skip_authorization=skip_authorization,
            authorization_ticket_resolver=authorization_ticket_resolver,
            target_environment=target_environment,
            operation_authorizer=operation_authorizer,
        )
        path = Path(database_path).expanduser()
        if not str(path) or str(path) == ":memory:":
            raise ValueError("sqlite queue requires a file database")
        self.database_path = path.absolute()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.database_path), timeout=30.0)
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def _initialize_schema(self) -> None:
        try:
            with self._connect() as connection:
                # Keep tables and marker atomic for concurrent local readers.
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS queue_meta "
                    "(key TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS queue_tasks (
                        task_id TEXT PRIMARY KEY,
                        schema_version TEXT NOT NULL,
                        record_json TEXT NOT NULL,
                        record_sha256 TEXT NOT NULL
                    )"""
                )
                row = connection.execute(
                    "SELECT value FROM queue_meta WHERE key = 'schema_version'"
                ).fetchone()
                if row is None:
                    connection.execute(
                        "INSERT INTO queue_meta(key, value) VALUES ('schema_version', ?)",
                        (SQLITE_QUEUE_SCHEMA_VERSION,),
                    )
                elif row[0] != SQLITE_QUEUE_SCHEMA_VERSION:
                    raise SqliteQueueIntegrityError("sqlite queue schema marker drift")
        except SqliteQueueIntegrityError:
            raise
        except sqlite3.Error as exc:
            raise SqliteQueueIntegrityError("sqlite queue schema initialization failed") from exc

    @staticmethod
    def _assert_schema(connection: sqlite3.Connection) -> None:
        row = connection.execute(
            "SELECT value FROM queue_meta WHERE key = 'schema_version'"
        ).fetchone()
        if row is None or row[0] != SQLITE_QUEUE_SCHEMA_VERSION:
            raise SqliteQueueIntegrityError("sqlite queue schema marker drift")

    @contextmanager
    def _write_transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._assert_schema(connection)
            yield connection
            connection.commit()
        except SqliteQueueIntegrityError:
            connection.rollback()
            raise
        except (sqlite3.Error, ValidationError, TypeError, ValueError) as exc:
            connection.rollback()
            if isinstance(exc, ValueError):
                raise
            raise SqliteQueueIntegrityError("sqlite queue transaction failed") from exc
        finally:
            connection.close()

    @contextmanager
    def _read_connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            self._assert_schema(connection)
            yield connection
        except SqliteQueueIntegrityError:
            raise
        except sqlite3.Error as exc:
            raise SqliteQueueIntegrityError("sqlite queue read failed") from exc
        finally:
            connection.close()

    @staticmethod
    def _load_task(connection: sqlite3.Connection, task_id: str) -> QueueTaskRecord | None:
        row = connection.execute(
            "SELECT task_id, schema_version, record_json, record_sha256 "
            "FROM queue_tasks WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        return None if row is None else _record_from_row(row)

    def _load_all(self, connection: sqlite3.Connection) -> list[QueueTaskRecord]:
        rows = connection.execute(
            "SELECT task_id, schema_version, record_json, record_sha256 "
            "FROM queue_tasks ORDER BY task_id"
        ).fetchall()
        return [_record_from_row(row) for row in rows]

    @staticmethod
    def _store_record(connection: sqlite3.Connection, record: QueueTaskRecord) -> None:
        serialized, digest = _record_json(record)
        connection.execute(
            "UPDATE queue_tasks SET schema_version = ?, record_json = ?, record_sha256 = ? "
            "WHERE task_id = ?",
            (SQLITE_QUEUE_SCHEMA_VERSION, serialized, digest, record.spec.task_id),
        )

    def enqueue_task(self, spec: QueueTaskSpec) -> QueueTaskRecord:
        checked_spec = QueueTaskSpec.model_validate(spec.model_dump(mode="python"))
        state = (
            QueueTaskState.READY if not checked_spec.depends_on_task_ids else QueueTaskState.PENDING
        )
        record = QueueTaskRecord(spec=checked_spec, state=state, state_updated_at=datetime.now(UTC))
        try:
            with self._write_transaction() as connection:
                self._authorization.authorize(checked_spec, action="queue.enqueue")
                if self._load_task(connection, checked_spec.task_id) is not None:
                    raise ValueError(f"Task {checked_spec.task_id} already exists")
                serialized, digest = _record_json(record)
                connection.execute(
                    "INSERT INTO queue_tasks(task_id, schema_version, record_json, record_sha256) "
                    "VALUES (?, ?, ?, ?)",
                    (checked_spec.task_id, SQLITE_QUEUE_SCHEMA_VERSION, serialized, digest),
                )
        except SqliteQueueIntegrityError as exc:
            with self._read_connection() as connection:
                if self._load_task(connection, checked_spec.task_id) is not None:
                    raise ValueError(f"Task {checked_spec.task_id} already exists") from exc
            raise
        return record

    def get_ready_tasks(
        self, *, engine_family: str | None = None, limit: int = 10
    ) -> tuple[QueueTaskRecord, ...]:
        if type(limit) is not int or not 1 <= limit <= 10_000:
            raise ValueError("ready_task_limit_invalid")
        with self._read_connection() as connection:
            records = self._load_all(connection)
        by_id = {record.spec.task_id: record for record in records}
        priority_order = {
            QueueTaskPriority.CRITICAL: 0,
            QueueTaskPriority.HIGH: 1,
            QueueTaskPriority.NORMAL: 2,
            QueueTaskPriority.LOW: 3,
        }
        ready = [
            record
            for record in records
            if record.state == QueueTaskState.READY
            and (engine_family is None or record.spec.engine_family == engine_family)
            and all(
                dep_id in by_id
                and not completion_receipt_blockers(
                    by_id[dep_id].model_dump(mode="python"), dependency_task_id=dep_id
                )
                for dep_id in record.spec.depends_on_task_ids
            )
            and record.dispatch_claim_id is None
            and self._authorization.can_dispatch(record.spec)
        ]
        ready.sort(
            key=lambda record: (priority_order[record.spec.priority], record.spec.enqueued_at)
        )
        return tuple(ready[:limit])

    def mark_dispatched(
        self,
        *,
        task_id: str,
        run_id: str,
        runner_profile_ref: str,
        claim_id: str | None = None,
    ) -> QueueTaskRecord:
        return self._mark_dispatched(
            task_id=task_id,
            run_id=run_id,
            runner_profile_ref=runner_profile_ref,
            claim_id=claim_id,
        )

    def bind_recovered_dispatch(self, *, expected: QueueTaskRecord, run_id: str) -> QueueTaskRecord:
        expected = _checked_recovery_claim(expected, run_id)
        return self._mark_dispatched(
            task_id=expected.spec.task_id,
            run_id=run_id,
            runner_profile_ref=expected.spec.runner_profile_ref,
            claim_id=expected.dispatch_claim_id,
            expected=expected,
        )

    def _mark_dispatched(
        self,
        *,
        task_id: str,
        run_id: str,
        runner_profile_ref: str,
        claim_id: str | None,
        expected: QueueTaskRecord | None = None,
    ) -> QueueTaskRecord:
        if not run_id.strip() or not runner_profile_ref.strip():
            raise ValueError("dispatch identity must be non-empty")
        with self._write_transaction() as connection:
            task = self._load_task(connection, task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            if task.state != QueueTaskState.READY:
                raise ValueError(f"Task {task_id} is not in READY state (current: {task.state})")
            if task.dispatch_claim_id is not None and task.dispatch_claim_id != claim_id:
                raise ValueError("dispatch_claim_conflict")
            if claim_id is not None and task.dispatch_claim_id != claim_id:
                raise ValueError("dispatch_claim_conflict")
            if runner_profile_ref != task.spec.runner_profile_ref:
                raise ValueError("dispatch_runner_profile_mismatch")
            if expected is not None:
                _require_recovery_claim_match(task, expected)
            self._authorization.authorize(task.spec, action="queue.dispatch")
            if expected is not None:
                _require_recovery_claim_match(self._load_task(connection, task_id), expected)
            now = datetime.now(UTC)
            updated = task.model_copy(
                update={
                    "state": QueueTaskState.DISPATCHED,
                    "runner_state": RunnerQueueState.SUBMITTED,
                    "run_id": run_id,
                    "attempt_id": new_queue_attempt_id(),
                    "completion_receipt": None,
                    "produced_evidence_refs": (),
                    "dispatched_at": now,
                    "started_at": None,
                    "completed_at": None,
                    "state_updated_at": now,
                    "dispatch_claim_contract_version": None,
                    "dispatch_claim_id": None,
                    "dispatch_claimed_at": None,
                }
            )
            self._store_record(connection, updated)
        return updated

    def claim_ready_task(self, *, task_id: str, claim_id: str) -> QueueTaskRecord:
        if not task_id.strip() or not claim_id.strip():
            raise ValueError("dispatch_claim_identity_required")
        with self._write_transaction() as connection:
            task = self._load_task(connection, task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            if task.state != QueueTaskState.READY or task.dispatch_claim_id is not None:
                raise ValueError("dispatch_claim_conflict")
            self._authorization.authorize(task.spec, action="queue.dispatch")
            now = datetime.now(UTC)
            updated = task.model_copy(
                update={
                    "dispatch_claim_contract_version": QUEUE_DISPATCH_CLAIM_CONTRACT_VERSION,
                    "dispatch_claim_id": claim_id,
                    "dispatch_claimed_at": now,
                    "state_updated_at": now,
                }
            )
            self._store_record(connection, updated)
        return updated

    def release_dispatch_claim(self, *, task_id: str, claim_id: str) -> QueueTaskRecord:
        with self._write_transaction() as connection:
            task = self._load_task(connection, task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            if task.state != QueueTaskState.READY or task.dispatch_claim_id != claim_id:
                raise ValueError("dispatch_claim_conflict")
            updated = task.model_copy(
                update={
                    "dispatch_claim_contract_version": None,
                    "dispatch_claim_id": None,
                    "dispatch_claimed_at": None,
                    "state_updated_at": datetime.now(UTC),
                }
            )
            self._store_record(connection, updated)
        return updated

    def get_dispatch_claims(self, *, limit: int = 1000) -> tuple[QueueTaskRecord, ...]:
        if type(limit) is not int or not 1 <= limit <= 10_000:
            raise ValueError("dispatch_claim_limit_invalid")
        with self._read_connection() as connection:
            return tuple(
                record
                for record in self._load_all(connection)
                if record.state == QueueTaskState.READY and record.dispatch_claim_id is not None
            )[:limit]

    def update_runner_state(
        self,
        *,
        task_id: str,
        runner_state: RunnerQueueState,
        failure_message: str | None = None,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        state_mapping = {
            RunnerQueueState.RUNNING: QueueTaskState.RUNNING,
            RunnerQueueState.COMPLETED: QueueTaskState.COMPLETED,
            RunnerQueueState.FAILED: QueueTaskState.FAILED,
            RunnerQueueState.CANCELLED: QueueTaskState.CANCELLED,
            RunnerQueueState.BLOCKED: QueueTaskState.BLOCKED,
        }
        with self._write_transaction() as connection:
            task = self._load_task(connection, task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            _require_current_attempt(
                task,
                expected_run_id=expected_run_id,
                expected_attempt_id=expected_attempt_id,
            )
            new_state = state_mapping.get(runner_state, task.state)
            if runner_state == RunnerQueueState.COMPLETED:
                new_state = task.state
            now = datetime.now(UTC)
            terminal = new_state in {
                QueueTaskState.COMPLETED,
                QueueTaskState.FAILED,
                QueueTaskState.CANCELLED,
            }
            updated = task.model_copy(
                update={
                    "state": new_state,
                    "runner_state": runner_state,
                    "started_at": task.started_at or now
                    if new_state == QueueTaskState.RUNNING
                    else task.started_at,
                    "completed_at": now if terminal else task.completed_at,
                    "failure_message": failure_message
                    if failure_message is not None
                    else task.failure_message,
                    "state_updated_at": now,
                }
            )
            self._store_record(connection, updated)
            if new_state == QueueTaskState.COMPLETED:
                self._release_dependents(connection, task_id)
        return updated

    def mark_completed(
        self,
        *,
        task_id: str,
        evidence_refs: tuple[str, ...],
        completion_receipt: CompletionOutputReceipt | None = None,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        with self._write_transaction() as connection:
            task = self._load_task(connection, task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            _require_current_attempt(
                task,
                expected_run_id=expected_run_id,
                expected_attempt_id=expected_attempt_id,
            )
            if task.state not in {
                QueueTaskState.DISPATCHED,
                QueueTaskState.RUNNING,
                QueueTaskState.COMPLETED,
            } or task.completion_receipt:
                raise ValueError(f"Task {task_id} is not awaiting completion collection (current: {task.state})")
            receipt = checked_completion_output_receipt(
                task_id=task.spec.task_id,
                run_id=task.run_id,
                attempt_id=task.attempt_id or task.run_id,
                output_refs=evidence_refs,
                receipt=completion_receipt,
            )
            now = datetime.now(UTC)
            updated = task.model_copy(
                update={
                    "state": QueueTaskState.COMPLETED,
                    "runner_state": RunnerQueueState.COMPLETED,
                    "completed_at": now,
                    "state_updated_at": now,
                    "produced_evidence_refs": tuple(evidence_refs),
                    "attempt_id": task.attempt_id or task.run_id,
                    "completion_receipt": receipt,
                }
            )
            self._store_record(connection, updated)
            self._release_dependents(connection, task_id)
        return updated

    def mark_failed(
        self,
        *,
        task_id: str,
        failure_message: str,
        retryable: bool = True,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        if not failure_message.strip():
            raise ValueError("failure_message must be non-empty")
        with self._write_transaction() as connection:
            task = self._load_task(connection, task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            _require_current_attempt(
                task,
                expected_run_id=expected_run_id,
                expected_attempt_id=expected_attempt_id,
            )
            can_retry = retryable and task.retry_count < task.max_retries
            now = datetime.now(UTC)
            if can_retry:
                updated = task.model_copy(
                    update={
                        "state": QueueTaskState.READY,
                        "runner_state": None,
                        "run_id": None,
                        "attempt_id": None,
                        "completion_receipt": None,
                        "dispatched_at": None,
                        "started_at": None,
                        "completed_at": None,
                        "failure_message": failure_message,
                        "retry_count": task.retry_count + 1,
                        "state_updated_at": now,
                        "produced_evidence_refs": (),
                        "dispatch_claim_contract_version": None,
                        "dispatch_claim_id": None,
                        "dispatch_claimed_at": None,
                    }
                )
            else:
                updated = task.model_copy(
                    update={
                        "state": QueueTaskState.FAILED,
                        "runner_state": RunnerQueueState.FAILED,
                        "completed_at": now,
                        "failure_message": failure_message,
                        "state_updated_at": now,
                        "dispatch_claim_contract_version": None,
                        "dispatch_claim_id": None,
                        "dispatch_claimed_at": None,
                    }
                )
            self._store_record(connection, updated)
        return updated

    def get_active_tasks(self, *, limit: int = 1000) -> tuple[QueueTaskRecord, ...]:
        if type(limit) is not int or not 1 <= limit <= 10_000:
            raise ValueError("active_task_limit_invalid")
        with self._read_connection() as connection:
            records = self._load_all(connection)
        active = [
            record
            for record in records
            if record.state in {QueueTaskState.DISPATCHED, QueueTaskState.RUNNING}
        ]
        return tuple(sorted(active, key=lambda record: record.state_updated_at)[:limit])

    def get_task(self, task_id: str) -> QueueTaskRecord | None:
        with self._read_connection() as connection:
            return self._load_task(connection, task_id)

    def get_metrics(self) -> QueueConsumerMetrics:
        with self._read_connection() as connection:
            records = self._load_all(connection)
        counts = {state: 0 for state in QueueTaskState}
        now = datetime.now(UTC)
        pending_ages: list[float] = []
        for record in records:
            counts[record.state] += 1
            if record.state == QueueTaskState.PENDING:
                pending_ages.append((now - record.spec.enqueued_at).total_seconds())
        return QueueConsumerMetrics(
            pending_count=counts[QueueTaskState.PENDING],
            ready_count=counts[QueueTaskState.READY],
            dispatched_count=counts[QueueTaskState.DISPATCHED],
            running_count=counts[QueueTaskState.RUNNING],
            completed_count=counts[QueueTaskState.COMPLETED],
            failed_count=counts[QueueTaskState.FAILED],
            blocked_count=counts[QueueTaskState.BLOCKED],
            oldest_pending_age_seconds=max(pending_ages) if pending_ages else None,
            observed_at=now,
        )

    def cancel_task(
        self,
        task_id: str,
        *,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        with self._write_transaction() as connection:
            task = self._load_task(connection, task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            _require_current_attempt(
                task,
                expected_run_id=expected_run_id,
                expected_attempt_id=expected_attempt_id,
            )
            if task.is_terminal:
                raise ValueError(f"Task {task_id} is already terminal (state: {task.state})")
            now = datetime.now(UTC)
            updated = task.model_copy(
                update={
                    "state": QueueTaskState.CANCELLED,
                    "runner_state": RunnerQueueState.CANCELLED if task.runner_state else None,
                    "completed_at": now,
                    "failure_message": "Cancelled by user",
                    "state_updated_at": now,
                    "dispatch_claim_contract_version": None,
                    "dispatch_claim_id": None,
                    "dispatch_claimed_at": None,
                }
            )
            self._store_record(connection, updated)
        return updated

    def _release_dependents(self, connection: sqlite3.Connection, completed_task_id: str) -> None:
        records = self._load_all(connection)
        by_id = {record.spec.task_id: record for record in records}
        now = datetime.now(UTC)
        for record in records:
            if record.state != QueueTaskState.PENDING:
                continue
            if completed_task_id not in record.spec.depends_on_task_ids:
                continue
            if not all(
                dep_id in by_id
                and not completion_receipt_blockers(
                    by_id[dep_id].model_dump(mode="python"), dependency_task_id=dep_id
                )
                for dep_id in record.spec.depends_on_task_ids
            ):
                continue
            self._store_record(
                connection,
                record.model_copy(update={"state": QueueTaskState.READY, "state_updated_at": now}),
            )


def read_sqlite_queue_tasks(
    *, database_path: str | Path, task_ids: Sequence[str]
) -> tuple[QueueTaskRecord, ...]:
    """Read an explicit task set from an existing file in one read transaction.

    This does not construct the writer, initialize schema, or modify queue data.
    Missing tasks fail the whole read. Results follow the requested ID order and
    retain the existing schema/digest/identity/state validation. The caller owns
    project path admission; this library function imposes no project directory.

    SQLite may coordinate WAL sidecar/shared-memory files even with mode=ro;
    this is a read-only database connection, not an immutable filesystem view.
    Never use immutable=1 here: the queue may have a concurrent writer.
    """
    if isinstance(task_ids, (str, bytes)) or not isinstance(task_ids, Sequence):
        raise ValueError("task_ids must contain 1..1000 distinct nonempty strings")
    # Copy before opening so mutation of a caller-owned list cannot change the
    # selection during the transaction.
    selected_ids = tuple(task_ids)
    if (
        not 1 <= len(selected_ids) <= 1000
        or any(not isinstance(task_id, str) or not task_id.strip() for task_id in selected_ids)
        or len(set(selected_ids)) != len(selected_ids)
    ):
        raise ValueError("task_ids must contain 1..1000 distinct nonempty strings")
    path = Path(database_path).expanduser().absolute()
    if not path.is_file():
        raise ValueError("sqlite queue reader requires an existing database file")
    try:
        # as_uri escapes ?, # and % in filesystem names; mode=ro never creates a
        # missing database even if it disappears after the existence check.
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5.0)) as conn:
            conn.execute("PRAGMA query_only = ON")
            conn.execute("BEGIN")
            SqliteQueueConsumer._assert_schema(conn)
            records = []
            for task_id in selected_ids:
                record = SqliteQueueConsumer._load_task(conn, task_id)
                if record is None:
                    raise ValueError(f"Task {task_id} not found")
                records.append(record)
            return tuple(records)
    except sqlite3.Error as exc:
        raise SqliteQueueIntegrityError("sqlite queue read-only snapshot failed") from exc


__all__ = [
    "SQLITE_QUEUE_SCHEMA_VERSION",
    "SqliteQueueConsumer",
    "SqliteQueueIntegrityError",
    "read_sqlite_queue_tasks",
]
