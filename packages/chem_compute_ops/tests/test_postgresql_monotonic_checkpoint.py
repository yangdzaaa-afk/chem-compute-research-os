from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    issue_authorization_ticket_from_decision,
)
from chem_compute_core.contracts import SecretRef, SecretScope
from chem_compute_core.metadata_store import build_postgresql_metadata_store_profile

from chem_compute_core import (
    MonotonicCheckpointAppendRequest,
    MonotonicCheckpointAppendStatus,
    MonotonicCheckpointRecord,
)
from chem_compute_ops import (
    MonotonicCheckpointAuthorityError,
    PostgresqlMonotonicCheckpointStore,
)

PROFILE_ID = "vasp-catalog-authority.task-0206.fake"
AUTHORIZATION_ID = "auth.task-0206.catalog-authority.fake"
TARGET_ENVIRONMENT = "database:postgresql:task-0206-fake"
SCHEMA_NAME = "task_0206_fake"
USER_ENV = "CHEM_COMPUTE_TEST_MONOTONIC_USER"
PASSWORD_ENV = "CHEM_COMPUTE_TEST_MONOTONIC_PASSWORD"


def test_postgresql_checkpoint_appends_first_record_and_advances_partition_chain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(USER_ENV, "checkpoint-user")
    monkeypatch.setenv(PASSWORD_ENV, "checkpoint-password")
    database = _FakeDatabase()
    store = _store(database)

    first_request = _request(partition="project-a", next_digest="a" * 64)
    first = store.append(first_request)
    assert first.status is MonotonicCheckpointAppendStatus.APPENDED
    assert first.latest is not None
    assert first.latest.sequence == 1
    assert first.latest.previous_record_sha256 is None
    assert first.latest.partition_sequence == 1
    assert first.latest.previous_partition_record_sha256 is None

    second_request = _request(
        partition="project-b",
        next_digest="b" * 64,
        expected_sequence=1,
        expected_record_sha256=first.latest.record_sha256,
    )
    second = store.append(second_request)
    assert second.status is MonotonicCheckpointAppendStatus.APPENDED
    assert second.latest is not None
    assert second.latest.sequence == 2
    assert second.latest.previous_record_sha256 == first.latest.record_sha256
    assert second.latest.partition_sequence == 1

    third_request = _request(
        partition="project-a",
        next_digest="c" * 64,
        expected_sequence=2,
        expected_record_sha256=second.latest.record_sha256,
        expected_partition_sequence=1,
        expected_partition_record_sha256="a" * 64,
    )
    third = store.append(third_request)
    assert third.status is MonotonicCheckpointAppendStatus.APPENDED
    assert third.latest is not None
    assert third.latest.sequence == 3
    assert third.latest.previous_record_sha256 == second.latest.record_sha256
    assert third.latest.partition_sequence == 2
    assert third.latest.previous_partition_record_sha256 == "a" * 64
    assert store.read_latest("runtime-profile-catalog") == third.latest
    assert store.read_latest_for_partition("runtime-profile-catalog", "project-a") == (
        third.latest
    )
    assert len(database.records) == 3
    assert any("pg_advisory_xact_lock" in statement for statement in database.statements)


def test_postgresql_checkpoint_rejects_stale_global_compare_and_swap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(USER_ENV, "checkpoint-user")
    monkeypatch.setenv(PASSWORD_ENV, "checkpoint-password")
    database = _FakeDatabase()
    store = _store(database)
    initial = store.append(_request(partition="project-a", next_digest="a" * 64))
    assert initial.latest is not None

    stale = store.append(
        _request(partition="project-b", next_digest="b" * 64)
    )

    assert stale.status is MonotonicCheckpointAppendStatus.CONFLICT
    assert stale.blockers == ("authority_sequence_conflict",)
    assert stale.latest == initial.latest
    assert len(database.records) == 1


def test_postgresql_checkpoint_rejects_stale_partition_compare_and_swap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(USER_ENV, "checkpoint-user")
    monkeypatch.setenv(PASSWORD_ENV, "checkpoint-password")
    database = _FakeDatabase()
    store = _store(database)
    first = store.append(_request(partition="project-a", next_digest="a" * 64))
    assert first.latest is not None
    second = store.append(
        _request(
            partition="project-b",
            next_digest="b" * 64,
            expected_sequence=1,
            expected_record_sha256=first.latest.record_sha256,
        )
    )
    assert second.latest is not None

    stale_partition = store.append(
        _request(
            partition="project-a",
            next_digest="c" * 64,
            expected_sequence=2,
            expected_record_sha256=second.latest.record_sha256,
        )
    )

    assert stale_partition.status is MonotonicCheckpointAppendStatus.CONFLICT
    assert stale_partition.blockers == ("partition_sequence_conflict",)
    assert stale_partition.latest == first.latest
    assert len(database.records) == 2


def test_postgresql_checkpoint_recognizes_idempotent_retry_after_other_partition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(USER_ENV, "checkpoint-user")
    monkeypatch.setenv(PASSWORD_ENV, "checkpoint-password")
    database = _FakeDatabase()
    store = _store(database)
    original_request = _request(partition="project-a", next_digest="a" * 64)
    first = store.append(original_request)
    assert first.latest is not None
    other = store.append(
        _request(
            partition="project-b",
            next_digest="b" * 64,
            expected_sequence=1,
            expected_record_sha256=first.latest.record_sha256,
        )
    )
    assert other.latest is not None

    retry = store.append(original_request)

    assert retry.status is MonotonicCheckpointAppendStatus.IDEMPOTENT_REPLAY
    assert retry.latest == first.latest
    assert len(database.records) == 2


def test_postgresql_checkpoint_fails_closed_when_database_role_can_mutate_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(USER_ENV, "checkpoint-user")
    monkeypatch.setenv(PASSWORD_ENV, "checkpoint-password")
    database = _FakeDatabase(role_row=(*_readonly_role_row()[:9], True, False, False))
    store = _store(database)

    with pytest.raises(
        MonotonicCheckpointAuthorityError,
        match="monotonic_checkpoint_authority_privileges_invalid",
    ):
        store.append(_request(partition="project-a", next_digest="a" * 64))

    assert database.records == []
    assert not any("insert into" in statement.lower() for statement in database.statements)


def test_postgresql_checkpoint_fails_closed_when_database_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(USER_ENV, "checkpoint-user")
    monkeypatch.setenv(PASSWORD_ENV, "checkpoint-password")

    def unavailable(*_args: object, **_kwargs: Any) -> None:
        raise psycopg.OperationalError("private connection details")

    store = _store(unavailable)

    with pytest.raises(
        MonotonicCheckpointAuthorityError,
        match="monotonic_checkpoint_authority_append_failed",
    ) as failure:
        store.append(_request(partition="project-a", next_digest="a" * 64))

    assert "private connection details" not in str(failure.value)


def _store(database: _FakeDatabase | Any) -> PostgresqlMonotonicCheckpointStore:
    return PostgresqlMonotonicCheckpointStore(
        _profile(),
        ticket=_ticket(),
        operator="codex.test",
        purpose="test monotonic PostgreSQL checkpoint behavior without a database",
        connect_factory=database.connect if isinstance(database, _FakeDatabase) else database,
    )


def _profile():
    return build_postgresql_metadata_store_profile(
        profile_id=PROFILE_ID,
        database_uri="postgresql://127.0.0.1:55427/task_0206_fake",
        authorization_ref=AUTHORIZATION_ID,
        target_environment=TARGET_ENVIRONMENT,
        schema_name=SCHEMA_NAME,
        username_secret_ref=SecretRef(
            secret_id="secret.task-0206.monotonic.user",
            env_var=USER_ENV,
            scope=SecretScope.STAGING,
        ),
        password_secret_ref=SecretRef(
            secret_id="secret.task-0206.monotonic.password",
            env_var=PASSWORD_ENV,
            scope=SecretScope.STAGING,
        ),
        shared_infrastructure_allowed=True,
        ssl_mode="verify-full",
        max_storage_mb=16,
    )


def _ticket():
    return issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id=AUTHORIZATION_ID,
            approval_decision_ref="operator.task-0206.monotonic.fake",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=[
                "storage.monotonic_checkpoint.read",
                "storage.monotonic_checkpoint.append",
            ],
            runner_profile_refs=[PROFILE_ID],
            allowed_commands=[f"monotonic.read:{PROFILE_ID}", f"monotonic.append:{PROFILE_ID}"],
            resource_limits={"max_storage_mb": 16.0},
            target_environment=TARGET_ENVIRONMENT,
            stop_conditions=["stop on checkpoint conflict or authority failure"],
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )


def _request(
    *,
    partition: str,
    next_digest: str,
    expected_sequence: int = 0,
    expected_record_sha256: str | None = None,
    expected_partition_sequence: int = 0,
    expected_partition_record_sha256: str | None = None,
) -> MonotonicCheckpointAppendRequest:
    return MonotonicCheckpointAppendRequest(
        authority_id="runtime-profile-catalog",
        expected_sequence=expected_sequence,
        expected_record_sha256=expected_record_sha256,
        partition_key=partition,
        expected_partition_sequence=expected_partition_sequence,
        expected_partition_record_sha256=expected_partition_record_sha256,
        next_partition_record_sha256=next_digest,
    )


def _readonly_role_row() -> tuple[Any, ...]:
    return (False, "r", False, False, False, False, False, True, True, False, False, False)


class _FakeDatabase:
    def __init__(self, *, role_row: tuple[Any, ...] | None = None) -> None:
        self.records: list[MonotonicCheckpointRecord] = []
        self.role_row = role_row or _readonly_role_row()
        self.statements: list[str] = []

    def connect(self, *_args: object, **_kwargs: Any) -> _FakeConnection:
        return _FakeConnection(self)


class _FakeConnection:
    def __init__(self, database: _FakeDatabase) -> None:
        self.database = database

    def __enter__(self) -> _FakeConnection:
        self._snapshot = list(self.database.records)
        return self

    def __exit__(self, exception_type: object, *_args: object) -> None:
        if exception_type is not None:
            self.database.records = self._snapshot
        return None

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self.database)


class _FakeCursor:
    def __init__(self, database: _FakeDatabase) -> None:
        self.database = database
        self.rows: list[tuple[Any, ...]] = []

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, query: Any, params: tuple[Any, ...] | None = None) -> None:
        statement = query.as_string() if hasattr(query, "as_string") else str(query)
        normalized = statement.lower()
        self.database.statements.append(statement)
        self.rows = []
        if "from pg_roles" in normalized:
            self.rows = [self.database.role_row]
        elif "pg_advisory_xact_lock" in normalized:
            self.rows = []
        elif normalized.lstrip().startswith("insert into"):
            assert params is not None
            record = MonotonicCheckpointRecord(
                authority_id=str(params[0]),
                sequence=int(params[1]),
                previous_record_sha256=params[2],
                partition_key=str(params[3]),
                partition_sequence=int(params[4]),
                partition_record_sha256=str(params[5]),
                previous_partition_record_sha256=params[6],
                record_sha256=str(params[7]),
            )
            self.database.records.append(record)
        elif normalized.lstrip().startswith("select"):
            assert params is not None
            authority_id = str(params[0])
            rows = [record for record in self.database.records if record.authority_id == authority_id]
            if "and partition_key = %s" in normalized:
                partition_key = str(params[1])
                rows = [record for record in rows if record.partition_key == partition_key]
                rows = sorted(rows, key=lambda record: record.partition_sequence, reverse=True)
            else:
                rows = sorted(rows, key=lambda record: record.sequence, reverse=True)
            self.rows = [_record_row(rows[0])] if rows else []
        else:
            raise AssertionError(f"unexpected fake PostgreSQL statement: {statement}")

    def fetchone(self) -> tuple[Any, ...] | None:
        return self.rows[0] if self.rows else None


def _record_row(record: MonotonicCheckpointRecord) -> tuple[Any, ...]:
    return (
        record.authority_id,
        record.sequence,
        record.previous_record_sha256,
        record.partition_key,
        record.partition_sequence,
        record.partition_record_sha256,
        record.previous_partition_record_sha256,
        record.record_sha256,
    )
