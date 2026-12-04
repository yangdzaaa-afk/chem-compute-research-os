from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from pydantic import ValidationError

_CREATE_TABLE_SQL = """
create table if not exists durable_state_records (
    scope text not null,
    entity_id text not null,
    schema_ref text not null,
    revision integer not null,
    payload_json text not null,
    payload_sha256 text not null,
    recorded_at text not null,
    primary key (scope, entity_id)
)
"""

_CREATE_HISTORY_TABLE_SQL = """
create table if not exists durable_state_record_history (
    scope text not null,
    entity_id text not null,
    schema_ref text not null,
    revision integer not null,
    payload_json text not null,
    payload_sha256 text not null,
    recorded_at text not null,
    primary key (scope, entity_id, revision)
)
"""


class DurableStateIntegrityError(ValueError):
    pass


class SqliteDurableStateStore:
    def __init__(
        self, *, database_path: Path, read_only: bool = False, initialize: bool = True
    ) -> None:
        path = Path(database_path)
        if not path.is_absolute():
            raise ValueError("durable state database path must be absolute")
        self.database_path = path
        self.read_only = read_only
        self._existing_only = not initialize
        if read_only or not initialize:
            try:
                with self._connect() as connection:
                    connection.execute("select 1 from durable_state_records limit 0")
                    connection.execute("select 1 from durable_state_record_history limit 0")
            except sqlite3.Error as exc:
                mode = "read-only" if read_only else "existing"
                raise DurableStateIntegrityError(f"durable state {mode} open failed") from exc
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self._connect() as connection:
                connection.execute(_CREATE_TABLE_SQL)
                history_exists = connection.execute(
                    "select 1 from sqlite_master where type = 'table' "
                    "and name = 'durable_state_record_history'"
                ).fetchone()
                connection.execute(_CREATE_HISTORY_TABLE_SQL)
                if not history_exists:
                    connection.execute(
                        """
                    insert or ignore into durable_state_record_history
                    (scope, entity_id, schema_ref, revision,
                     payload_json, payload_sha256, recorded_at)
                    select scope, entity_id, schema_ref, revision,
                           payload_json, payload_sha256, recorded_at
                    from durable_state_records
                    """
                    )
        except sqlite3.Error as exc:
            raise DurableStateIntegrityError(
                "durable state database initialization failed"
            ) from exc

    def read(self, key: DurableStateKey) -> DurableStateRecord | None:
        checked_key = DurableStateKey.model_validate(key.model_dump(mode="python"))
        try:
            with self._connect() as connection:
                row = connection.execute(
                    """
                    select scope, entity_id, schema_ref, revision,
                           payload_json, payload_sha256, recorded_at
                    from durable_state_records
                    where scope = ? and entity_id = ?
                    """,
                    (checked_key.scope, checked_key.entity_id),
                ).fetchone()
        except sqlite3.Error as exc:
            raise DurableStateIntegrityError("durable state read failed") from exc
        if row is None:
            return None
        return _record_from_row(row, expected_key=checked_key)

    def read_scope(
        self,
        scope: str,
        *,
        entity_prefix: str | None = None,
        limit: int = 1000,
    ) -> list[DurableStateRecord]:
        """Read current records in one scope for projection/recovery rebuilds.

        The method returns only current records, never history, and bounds the
        result so a malformed or unexpectedly large evidence root cannot turn a
        read-only rebuild into an unbounded operation.
        """

        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("durable state scope must be non-empty")
        if type(limit) is not int or limit < 1 or limit > 10_000:
            raise ValueError("durable state scope limit invalid")
        if entity_prefix is not None and not isinstance(entity_prefix, str):
            raise ValueError("durable state scope prefix invalid")
        prefix = entity_prefix
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    select scope, entity_id, schema_ref, revision,
                           payload_json, payload_sha256, recorded_at
                    from durable_state_records
                    where scope = ? and (? is null or substr(entity_id, 1, length(?)) = ?)
                    order by entity_id
                    limit ?
                    """,
                    (scope, prefix, prefix, prefix, limit + 1),
                ).fetchall()
        except sqlite3.Error as exc:
            raise DurableStateIntegrityError("durable state scope read failed") from exc
        if len(rows) > limit:
            raise ValueError("durable state scope limit exceeded")
        return [
            _record_from_row(
                row,
                expected_key=DurableStateKey(scope=str(row[0]), entity_id=str(row[1])),
            )
            for row in rows
        ]

    def read_scope_page(
        self, scope: str, *, after_entity_id: str | None = None, limit: int = 500
    ) -> list[DurableStateRecord]:
        """Read a bounded keyset page without truncating large project catalogs."""
        if not isinstance(scope, str) or not scope.strip():
            raise ValueError("durable state scope must be non-empty")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("durable state page limit invalid")
        if after_entity_id is not None:
            DurableStateKey(scope=scope, entity_id=after_entity_id)
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    "select scope, entity_id, schema_ref, revision, payload_json, payload_sha256, "
                    "recorded_at from durable_state_records "
                    "where scope = ? and (? is null or entity_id > ?) order by entity_id limit ?",
                    (scope, after_entity_id, after_entity_id, limit),
                ).fetchall()
        except sqlite3.Error as exc:
            raise DurableStateIntegrityError("durable state page read failed") from exc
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
        """Filter current state in SQL before reading a recent, bounded keyset page."""
        _validate_recent_page(scope, entity_prefix, payload_equals, before, limit)
        conditions = ["scope = ?", "substr(entity_id, 1, length(?)) = ?"]
        parameters: list[object] = [scope, entity_prefix, entity_prefix]
        for field, value in (payload_equals or {}).items():
            conditions.append("json_extract(payload_json, ?) = ?")
            parameters.extend(["$." + field, value])
        filters = " and ".join(conditions)
        page_filter = filters
        page_parameters = parameters.copy()
        if before:
            page_filter += " and (recorded_at < ? or (recorded_at = ? and entity_id < ?))"
            page_parameters.extend([before[0], before[0], before[1]])
        try:
            with self._connect() as connection:
                total = connection.execute(
                    "select count(*) from durable_state_records where " + filters, parameters
                ).fetchone()[0]
                rows = connection.execute(
                    "select scope, entity_id, schema_ref, revision, payload_json, payload_sha256, "
                    "recorded_at from durable_state_records where " + page_filter
                    + " order by recorded_at desc, entity_id desc limit ?",
                    [*page_parameters, limit],
                ).fetchall()
        except sqlite3.Error as exc:
            raise DurableStateIntegrityError("durable state recent page read failed") from exc
        return ([
            _record_from_row(row, expected_key=DurableStateKey(scope=str(row[0]), entity_id=str(row[1])))
            for row in rows
        ], total)

    def read_revision(self, key: DurableStateKey, revision: int) -> DurableStateRecord | None:
        """Read an immutable historical revision for a durable state key."""
        checked_key = DurableStateKey.model_validate(key.model_dump(mode="python"))
        if revision < 1:
            raise ValueError("durable state revision must be positive")
        try:
            with self._connect() as connection:
                row = connection.execute(
                    """
                    select scope, entity_id, schema_ref, revision,
                           payload_json, payload_sha256, recorded_at
                    from durable_state_record_history
                    where scope = ? and entity_id = ? and revision = ?
                    """,
                    (checked_key.scope, checked_key.entity_id, revision),
                ).fetchone()
        except sqlite3.Error as exc:
            raise DurableStateIntegrityError("durable state history read failed") from exc
        if row is None:
            return None
        return _record_from_row(row, expected_key=checked_key)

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
        connection = self._connect()
        try:
            connection.execute("begin immediate")
            row = connection.execute(
                """
                select scope, entity_id, schema_ref, revision,
                       payload_json, payload_sha256, recorded_at
                from durable_state_records
                where scope = ? and entity_id = ?
                """,
                (checked.key.scope, checked.key.entity_id),
            ).fetchone()
            current = None if row is None else _record_from_row(row, expected_key=checked.key)
            requested_sha256 = _payload_json_and_sha256(checked.payload)[1]
            if (
                current is not None
                and current.schema_ref == checked.schema_ref
                and current.payload_sha256 == requested_sha256
            ):
                connection.commit()
                return DurableStateWriteReceipt(
                    status=DurableStateWriteStatus.IDEMPOTENT_REPLAY,
                    current_revision=current.revision,
                    record=current,
                )

            current_revision = 0 if current is None else current.revision
            if current_revision != checked.expected_revision:
                connection.commit()
                return DurableStateWriteReceipt(
                    status=DurableStateWriteStatus.CONFLICT,
                    current_revision=current_revision,
                    record=current,
                    blockers=("revision_conflict",),
                )

            record = DurableStateRecord.issue(
                key=checked.key,
                schema_ref=checked.schema_ref,
                revision=current_revision + 1,
                payload=checked.payload,
                recorded_at=checked.recorded_at,
            )
            payload_json, _ = _payload_json_and_sha256(record.payload)
            if current is None:
                connection.execute(
                    """
                    insert into durable_state_records
                    (scope, entity_id, schema_ref, revision,
                     payload_json, payload_sha256, recorded_at)
                    values (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record.key.scope,
                        record.key.entity_id,
                        record.schema_ref,
                        record.revision,
                        payload_json,
                        record.payload_sha256,
                        record.recorded_at.isoformat(),
                    ),
                )
                status = DurableStateWriteStatus.CREATED
            else:
                cursor = connection.execute(
                    """
                    update durable_state_records
                    set schema_ref = ?, revision = ?, payload_json = ?,
                        payload_sha256 = ?, recorded_at = ?
                    where scope = ? and entity_id = ? and revision = ?
                    """,
                    (
                        record.schema_ref,
                        record.revision,
                        payload_json,
                        record.payload_sha256,
                        record.recorded_at.isoformat(),
                        record.key.scope,
                        record.key.entity_id,
                        checked.expected_revision,
                    ),
                )
                if cursor.rowcount != 1:
                    raise DurableStateIntegrityError(
                        "durable state compare-and-set lost its transaction lock"
                    )
                status = DurableStateWriteStatus.UPDATED
            history_json, history_sha256 = (
                _payload_json_and_sha256(history_payload)
                if history_payload is not None
                else (payload_json, record.payload_sha256)
            )
            if retain_history:
                connection.execute(
                    """
                insert into durable_state_record_history
                (scope, entity_id, schema_ref, revision,
                 payload_json, payload_sha256, recorded_at)
                values (?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        record.key.scope,
                        record.key.entity_id,
                        record.schema_ref,
                        record.revision,
                        history_json,
                        history_sha256,
                        record.recorded_at.isoformat(),
                    ),
                )
            connection.commit()
            return DurableStateWriteReceipt(
                status=status,
                current_revision=record.revision,
                record=record,
            )
        except DurableStateIntegrityError:
            connection.rollback()
            raise
        except (sqlite3.Error, ValidationError, TypeError, ValueError) as exc:
            connection.rollback()
            raise DurableStateIntegrityError("durable state write integrity failure") from exc
        finally:
            connection.close()

    def read_history(
        self, key: DurableStateKey, *, limit: int = 10_000
    ) -> list[DurableStateRecord]:
        """Read retained events in revision order; current-only updates leave gaps."""
        if type(limit) is not int or not 1 <= limit <= 100_000:
            raise ValueError("durable state history limit invalid")
        with self._connect() as connection:
            rows = connection.execute(
                "select scope, entity_id, schema_ref, revision, payload_json, "
                "payload_sha256, recorded_at from durable_state_record_history "
                "where scope = ? and entity_id = ? order by revision limit ?",
                (key.scope, key.entity_id, limit + 1),
            ).fetchall()
        if len(rows) > limit:
            raise ValueError("durable state history limit exceeded")
        return [_record_from_row(row, expected_key=key) for row in rows]

    def _connect(self) -> sqlite3.Connection:
        if self.read_only:
            return sqlite3.connect(self.database_path.as_uri() + "?mode=ro", uri=True, timeout=30.0)
        if self._existing_only:
            return sqlite3.connect(self.database_path.as_uri() + "?mode=rw", uri=True, timeout=30.0)
        return sqlite3.connect(self.database_path, timeout=30.0)


def _validate_recent_page(scope: Any, entity_prefix: Any, payload_equals: Any, before: Any, limit: Any) -> None:
    DurableStateKey(scope=scope, entity_id=entity_prefix)
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("durable state page limit invalid")
    if payload_equals is not None and (
        not isinstance(payload_equals, dict)
        or any(not isinstance(field, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", field)
               or not isinstance(value, str) for field, value in payload_equals.items())
    ):
        raise ValueError("durable state page filter invalid")
    if before is not None:
        if not isinstance(before, tuple) or len(before) != 2:
            raise ValueError("durable state page cursor invalid")
        DurableStateKey(scope=scope, entity_id=before[1])
        timestamp = datetime.fromisoformat(before[0])
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("durable state page cursor timestamp invalid")


def _record_from_row(
    row: tuple[object, ...],
    *,
    expected_key: DurableStateKey,
) -> DurableStateRecord:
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
            revision=int(str(row[3])),
            payload=payload,
            payload_sha256=str(row[5]),
            recorded_at=datetime.fromisoformat(str(row[6])),
        )
    except (json.JSONDecodeError, ValidationError, TypeError, ValueError) as exc:
        raise DurableStateIntegrityError("durable state record integrity check failed") from exc


def _payload_json_and_sha256(payload: dict[str, object]) -> tuple[str, str]:
    from hashlib import sha256

    payload_json = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return payload_json, sha256(payload_json.encode("utf-8")).hexdigest()


__all__ = ["DurableStateIntegrityError", "SqliteDurableStateStore"]
