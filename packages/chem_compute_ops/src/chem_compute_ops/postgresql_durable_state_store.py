"""PostgreSQL implementation of the durable state store used by daily task records.

Same contract and semantics as ``SqliteDurableStateStore``: one current row per
key, an immutable revision history, and optimistic compare-and-set. It is selected
for the daily MCP path when ``CHEM_COMPUTE_TASK_AUTHORITY_DSN`` is configured.

Credentials never appear in the DSN: the password comes from the standard libpq
``PGPASSFILE`` (or ``~/.pgpass``), so nothing secret is logged or stored here.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from pydantic import ValidationError

from chem_compute_ops.sqlite_durable_state_store import (
    DurableStateIntegrityError,
    _payload_json_and_sha256,
    _validate_recent_page,
)

_SCHEMA_RE = re.compile(r"[a-z_][a-z0-9_]{0,62}")


def validate_durable_state_dsn(dsn: str) -> str:
    """Accept only a credential-free postgresql:// DSN."""

    parts = urlsplit(dsn)
    if parts.scheme not in {"postgresql", "postgres"} or not parts.hostname or not parts.path:
        raise ValueError("durable_state_dsn_invalid")
    if parts.password:
        raise ValueError("durable_state_dsn_must_not_embed_password")
    if "password" in parts.query.lower():
        raise ValueError("durable_state_dsn_must_not_embed_password")
    return dsn


class PostgresqlDurableStateStore:
    def __init__(
        self,
        *,
        dsn: str,
        schema: str = "chem_compute_daily",
        read_only: bool = False,
        connect_timeout: int = 10,
    ) -> None:
        if not _SCHEMA_RE.fullmatch(schema):
            raise ValueError("durable_state_schema_invalid")
        self.dsn = validate_durable_state_dsn(dsn)
        self.schema = schema
        self.read_only = read_only
        self.connect_timeout = connect_timeout
        if not read_only:
            self._initialize()

    # -- public API (matches SqliteDurableStateStore) ---------------------------

    def read(self, key: DurableStateKey) -> DurableStateRecord | None:
        checked = DurableStateKey.model_validate(key.model_dump(mode="python"))
        row = self._fetchone(
            f"select scope, entity_id, schema_ref, revision, payload_json, payload_sha256, "
            f"recorded_at from {self.schema}.durable_state_records "
            "where scope = %s and entity_id = %s",
            (checked.scope, checked.entity_id),
        )
        return None if row is None else _record_from_row(row, expected_key=checked)

    def read_scope(
        self, scope: str, *, entity_prefix: str | None = None, limit: int = 1000
    ) -> list[DurableStateRecord]:
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("durable state scope must be non-empty")
        if type(limit) is not int or limit < 1 or limit > 10_000:
            raise ValueError("durable state scope limit invalid")
        if entity_prefix is not None and not isinstance(entity_prefix, str):
            raise ValueError("durable state scope prefix invalid")
        rows = self._fetchall(
            f"select scope, entity_id, schema_ref, revision, payload_json, payload_sha256, "
            f"recorded_at from {self.schema}.durable_state_records "
            "where scope = %s and (%s::text is null or left(entity_id, length(%s::text)) = %s) "
            "order by entity_id limit %s",
            (scope, entity_prefix, entity_prefix, entity_prefix, limit + 1),
        )
        if len(rows) > limit:
            raise ValueError("durable state scope limit exceeded")
        return [
            _record_from_row(row, expected_key=DurableStateKey(scope=row[0], entity_id=row[1]))
            for row in rows
        ]

    def read_scope_page(
        self, scope: str, *, after_entity_id: str | None = None, limit: int = 500
    ) -> list[DurableStateRecord]:
        """Read a bounded keyset page using the existing authority connection."""
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("durable state scope must be non-empty")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("durable state page limit invalid")
        if after_entity_id is not None:
            DurableStateKey(scope=scope, entity_id=after_entity_id)
        rows = self._fetchall(
            f"select scope, entity_id, schema_ref, revision, payload_json, payload_sha256, "
            f"recorded_at from {self.schema}.durable_state_records "
            "where scope = %s and (%s::text is null or entity_id > %s) order by entity_id limit %s",
            (scope, after_entity_id, after_entity_id, limit),
        )
        return [
            _record_from_row(
                row, expected_key=DurableStateKey(scope=str(row[0]), entity_id=str(row[1]))
            )
            for row in rows
        ]

    def read_scope_recent_page(
        self, scope: str, *, entity_prefix: str, payload_equals: dict[str, str] | None = None,
        before: tuple[str, str] | None = None, limit: int = 100,
    ) -> tuple[list[DurableStateRecord], int]:
        """Filter current state before reading a recent, bounded keyset page."""
        _validate_recent_page(scope, entity_prefix, payload_equals, before, limit)
        conditions = ["scope = %s", "left(entity_id, length(%s)) = %s"]
        parameters: list[object] = [scope, entity_prefix, entity_prefix]
        for field, value in (payload_equals or {}).items():
            conditions.append("payload_json::jsonb ->> %s = %s")
            parameters.extend([field, value])
        filters = " and ".join(conditions)
        total_row = self._fetchone(
            f"select count(*) from {self.schema}.durable_state_records where " + filters,
            tuple(parameters),
        )
        total = total_row[0] if total_row else 0
        if before:
            filters += " and (recorded_at < %s or (recorded_at = %s and entity_id < %s))"
            parameters.extend([before[0], before[0], before[1]])
        rows = self._fetchall(
            f"select scope, entity_id, schema_ref, revision, payload_json, payload_sha256, "
            f"recorded_at from {self.schema}.durable_state_records where " + filters
            + " order by recorded_at desc, entity_id desc limit %s",
            (*parameters, limit),
        )
        return ([
            _record_from_row(row, expected_key=DurableStateKey(scope=row[0], entity_id=row[1]))
            for row in rows
        ], int(total))

    def read_revision(self, key: DurableStateKey, revision: int) -> DurableStateRecord | None:
        checked = DurableStateKey.model_validate(key.model_dump(mode="python"))
        if revision < 1:
            raise ValueError("durable state revision must be positive")
        row = self._fetchone(
            f"select scope, entity_id, schema_ref, revision, payload_json, payload_sha256, "
            f"recorded_at from {self.schema}.durable_state_record_history "
            "where scope = %s and entity_id = %s and revision = %s",
            (checked.scope, checked.entity_id, revision),
        )
        return None if row is None else _record_from_row(row, expected_key=checked)

    def compare_and_set(
        self,
        request: DurableStateWriteRequest,
        *,
        retain_history: bool = True,
        history_payload: dict[str, object] | None = None,
    ) -> DurableStateWriteReceipt:
        if self.read_only:
            raise DurableStateIntegrityError("durable state store is read-only")
        checked = DurableStateWriteRequest.model_validate(request.model_dump(mode="python"))
        psycopg = _psycopg()
        try:
            with (
                self._connect() as connection,
                connection.transaction(),
                connection.cursor() as cursor,
            ):
                cursor.execute(
                    f"select scope, entity_id, schema_ref, revision, payload_json, "
                    f"payload_sha256, recorded_at from {self.schema}.durable_state_records "
                    "where scope = %s and entity_id = %s for update",
                    (checked.key.scope, checked.key.entity_id),
                )
                row = cursor.fetchone()
                current = None if row is None else _record_from_row(row, expected_key=checked.key)
                requested_sha256 = _payload_json_and_sha256(checked.payload)[1]
                if (
                    current is not None
                    and current.schema_ref == checked.schema_ref
                    and current.payload_sha256 == requested_sha256
                ):
                    return DurableStateWriteReceipt(
                        status=DurableStateWriteStatus.IDEMPOTENT_REPLAY,
                        current_revision=current.revision,
                        record=current,
                    )
                current_revision = 0 if current is None else current.revision
                if current_revision != checked.expected_revision:
                    return _conflict(current_revision, current)
                record = DurableStateRecord.issue(
                    key=checked.key,
                    schema_ref=checked.schema_ref,
                    revision=current_revision + 1,
                    payload=checked.payload,
                    recorded_at=checked.recorded_at,
                )
                payload_json, _ = _payload_json_and_sha256(record.payload)
                values = (
                    record.key.scope,
                    record.key.entity_id,
                    record.schema_ref,
                    record.revision,
                    payload_json,
                    record.payload_sha256,
                    record.recorded_at.isoformat(),
                )
                if current is None:
                    # A concurrent first writer wins; the loser reports a conflict.
                    cursor.execute(
                        f"insert into {self.schema}.durable_state_records "
                        "(scope, entity_id, schema_ref, revision, payload_json, "
                        "payload_sha256, recorded_at) values (%s,%s,%s,%s,%s,%s,%s) "
                        "on conflict (scope, entity_id) do nothing",
                        values,
                    )
                    if cursor.rowcount != 1:
                        return _conflict(0, None)
                    status = DurableStateWriteStatus.CREATED
                else:
                    cursor.execute(
                        f"update {self.schema}.durable_state_records set schema_ref = %s, "
                        "revision = %s, payload_json = %s, payload_sha256 = %s, "
                        "recorded_at = %s where scope = %s and entity_id = %s "
                        "and revision = %s",
                        (*values[2:], record.key.scope, record.key.entity_id, current_revision),
                    )
                    if cursor.rowcount != 1:
                        raise DurableStateIntegrityError(
                            "durable state compare-and-set lost its row lock"
                        )
                    status = DurableStateWriteStatus.UPDATED
                history_json, history_sha256 = (
                    _payload_json_and_sha256(history_payload)
                    if history_payload is not None
                    else (payload_json, record.payload_sha256)
                )
                if retain_history:
                    cursor.execute(
                        f"insert into {self.schema}.durable_state_record_history "
                        "(scope, entity_id, schema_ref, revision, payload_json, "
                        "payload_sha256, recorded_at) values (%s,%s,%s,%s,%s,%s,%s)",
                        (*values[:4], history_json, history_sha256, values[6]),
                    )
                return DurableStateWriteReceipt(
                    status=status, current_revision=record.revision, record=record
                )
        except DurableStateIntegrityError:
            raise
        except (psycopg.Error, ValidationError, TypeError, ValueError) as exc:
            raise DurableStateIntegrityError("durable state write integrity failure") from exc

    def read_history(
        self, key: DurableStateKey, *, limit: int = 10_000
    ) -> list[DurableStateRecord]:
        """Read retained events in revision order; current-only updates leave gaps."""
        if type(limit) is not int or not 1 <= limit <= 100_000:
            raise ValueError("durable state history limit invalid")
        rows = self._fetchall(
            f"select scope, entity_id, schema_ref, revision, payload_json, payload_sha256, "
            f"recorded_at from {self.schema}.durable_state_record_history "
            "where scope = %s and entity_id = %s order by revision limit %s",
            (key.scope, key.entity_id, limit + 1),
        )
        if len(rows) > limit:
            raise ValueError("durable state history limit exceeded")
        return [_record_from_row(row, expected_key=key) for row in rows]

    # -- internals -------------------------------------------------------------

    def _initialize(self) -> None:
        psycopg = _psycopg()
        statements = [
            f"create schema if not exists {self.schema}",
            f"""create table if not exists {self.schema}.durable_state_records (
                scope text not null, entity_id text not null, schema_ref text not null,
                revision integer not null check (revision >= 1), payload_json text not null,
                payload_sha256 text not null, recorded_at text not null,
                primary key (scope, entity_id))""",
            f"""create table if not exists {self.schema}.durable_state_record_history (
                scope text not null, entity_id text not null, schema_ref text not null,
                revision integer not null check (revision >= 1), payload_json text not null,
                payload_sha256 text not null, recorded_at text not null,
                primary key (scope, entity_id, revision))""",
        ]
        try:
            with self._connect() as connection, connection.transaction():
                for statement in statements:
                    connection.execute(statement)
        except psycopg.Error as exc:
            raise DurableStateIntegrityError(
                "durable state database initialization failed"
            ) from exc

    def _connect(self) -> Any:
        psycopg = _psycopg()
        try:
            return psycopg.connect(
                self.dsn,
                connect_timeout=self.connect_timeout,
                application_name="chem-compute-durable-state",
                autocommit=True,
            )
        except psycopg.Error as exc:
            raise DurableStateIntegrityError("durable state database connect failed") from exc

    def _fetchone(self, query: str, params: tuple[object, ...]) -> tuple[Any, ...] | None:
        rows = self._fetchall(query, params)
        return rows[0] if rows else None

    def _fetchall(self, query: str, params: tuple[object, ...]) -> list[tuple[Any, ...]]:
        psycopg = _psycopg()
        try:
            with self._connect() as connection:
                if self.read_only:
                    connection.execute("set session characteristics as transaction read only")
                return list(connection.execute(query, params).fetchall())
        except psycopg.errors.UndefinedTable:
            # A schema nobody has written to yet holds no records; read-only
            # stores never create tables, so treat this as empty, not corrupt.
            return []
        except psycopg.Error as exc:
            raise DurableStateIntegrityError("durable state read failed") from exc


def _psycopg() -> Any:
    try:
        import psycopg
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise DurableStateIntegrityError("psycopg is required for PostgreSQL state") from exc
    return psycopg


def _conflict(
    current_revision: int, current: DurableStateRecord | None
) -> DurableStateWriteReceipt:
    return DurableStateWriteReceipt(
        status=DurableStateWriteStatus.CONFLICT,
        current_revision=current_revision,
        record=current,
        blockers=("revision_conflict",),
    )


def _record_from_row(row: tuple[Any, ...], *, expected_key: DurableStateKey) -> DurableStateRecord:
    try:
        key = DurableStateKey(scope=str(row[0]), entity_id=str(row[1]))
        if key != expected_key:
            raise ValueError("durable state row key mismatch")
        payload = json.loads(str(row[4]))
        if not isinstance(payload, dict):
            raise ValueError("durable state payload must be an object")
        return DurableStateRecord(
            key=key,
            schema_ref=str(row[2]),
            revision=int(row[3]),
            payload=payload,
            payload_sha256=str(row[5]),
            recorded_at=datetime.fromisoformat(str(row[6])),
        )
    except (json.JSONDecodeError, ValidationError, TypeError, ValueError) as exc:
        raise DurableStateIntegrityError("durable state record integrity check failed") from exc


__all__ = ["PostgresqlDurableStateStore", "validate_durable_state_dsn"]
