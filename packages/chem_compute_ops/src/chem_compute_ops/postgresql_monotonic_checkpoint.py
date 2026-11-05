from __future__ import annotations

import os
from collections.abc import Callable
from hashlib import sha256
from typing import Any

import psycopg
from psycopg import sql

from chem_compute_core import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationReceiptJournal,
    AuthorizationTicketModel,
    MetadataStoreBackend,
    MetadataStoreMigration,
    MetadataStoreProfile,
    MonotonicCheckpointAppendReceipt,
    MonotonicCheckpointAppendRequest,
    MonotonicCheckpointAppendStatus,
    MonotonicCheckpointRecord,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import DomainRef, GateStatus

_TABLE_NAME = "chem_compute_monotonic_checkpoints"
_ConnectFactory = Callable[..., Any]


class MonotonicCheckpointAuthorityError(RuntimeError):
    """Sanitized failure from a PostgreSQL-backed monotonic checkpoint authority."""


class PostgresqlMonotonicCheckpointStore:
    """Append-only checkpoint history on a separately administered PostgreSQL service."""

    def __init__(
        self,
        profile: MetadataStoreProfile,
        *,
        ticket: AuthorizationTicketModel | None,
        operator: str,
        purpose: str,
        connect_factory: _ConnectFactory | None = None,
    ) -> None:
        if profile.backend != MetadataStoreBackend.POSTGRESQL:
            raise ValueError("monotonic checkpoint authority requires PostgreSQL")
        if not profile.shared_infrastructure_allowed or profile.ssl_mode != "verify-full":
            raise ValueError("monotonic checkpoint authority requires verified shared PostgreSQL")
        if profile.authorization_ref != getattr(ticket, "authorization_ticket_id", None):
            raise ValueError("monotonic checkpoint profile authorization mismatch")
        if profile.profile_id not in (ticket.runner_profile_refs if ticket else ()):
            raise ValueError("monotonic checkpoint profile is not authorized by its ticket")
        self.profile = profile
        self.ticket = ticket
        self.operator = operator
        self.purpose = purpose
        self._connect_factory: _ConnectFactory = connect_factory or psycopg.connect
        self._authorization_receipts = AuthorizationReceiptJournal()

    def get_authorization_receipt(
        self,
        receipt_ref: DomainRef | str,
    ) -> AuthorizationEvidenceReceiptModel:
        return self._authorization_receipts.get(receipt_ref)

    def read_latest(self, authority_id: str) -> MonotonicCheckpointRecord | None:
        self._authorize("storage.monotonic_checkpoint.read", f"monotonic.read:{self.profile.profile_id}")
        try:
            with self._connect() as connection, connection.cursor() as cursor:
                self._verify_runtime_role(cursor)
                cursor.execute(
                    sql.SQL(
                        """
                        select authority_id, sequence, previous_record_sha256,
                               partition_key, partition_sequence,
                               partition_record_sha256, previous_partition_record_sha256,
                               record_sha256
                        from {}.{}
                        where authority_id = %s
                        order by sequence desc
                        limit 1
                        """
                    ).format(
                        sql.Identifier(self.profile.schema_name),
                        sql.Identifier(_TABLE_NAME),
                    ),
                    (authority_id,),
                )
                return _record_from_row(cursor.fetchone())
        except MonotonicCheckpointAuthorityError:
            raise
        except (_SecretResolutionError, psycopg.Error, TypeError, ValueError) as exc:
            raise MonotonicCheckpointAuthorityError(
                "monotonic_checkpoint_authority_read_failed"
            ) from exc

    def read_latest_for_partition(
        self,
        authority_id: str,
        partition_key: str,
    ) -> MonotonicCheckpointRecord | None:
        self._authorize("storage.monotonic_checkpoint.read", f"monotonic.read:{self.profile.profile_id}")
        try:
            with self._connect() as connection, connection.cursor() as cursor:
                self._verify_runtime_role(cursor)
                cursor.execute(
                    sql.SQL(
                        """
                        select authority_id, sequence, previous_record_sha256,
                               partition_key, partition_sequence,
                               partition_record_sha256, previous_partition_record_sha256,
                               record_sha256
                        from {}.{}
                        where authority_id = %s and partition_key = %s
                        order by sequence desc
                        limit 1
                        """
                    ).format(
                        sql.Identifier(self.profile.schema_name),
                        sql.Identifier(_TABLE_NAME),
                    ),
                    (authority_id, partition_key),
                )
                return _record_from_row(cursor.fetchone())
        except MonotonicCheckpointAuthorityError:
            raise
        except (_SecretResolutionError, psycopg.Error, TypeError, ValueError) as exc:
            raise MonotonicCheckpointAuthorityError(
                "monotonic_checkpoint_authority_read_failed"
            ) from exc

    def append(
        self,
        request: MonotonicCheckpointAppendRequest,
    ) -> MonotonicCheckpointAppendReceipt:
        checked = MonotonicCheckpointAppendRequest.model_validate(
            request.model_dump(mode="python")
        )
        command = f"monotonic.append:{self.profile.profile_id}"
        self._authorize("storage.monotonic_checkpoint.append", command)
        try:
            with self._connect() as connection, connection.cursor() as cursor:
                self._verify_runtime_role(cursor)
                cursor.execute(
                    "select pg_advisory_xact_lock(%s)",
                    (_lock_key(checked.authority_id),),
                )
                latest = self._read_latest(cursor, checked.authority_id)
                partition_latest = self._read_latest_for_partition(
                    cursor,
                    checked.authority_id,
                    checked.partition_key,
                )
                if _is_idempotent_retry(checked, partition_latest):
                    return MonotonicCheckpointAppendReceipt(
                        status=MonotonicCheckpointAppendStatus.IDEMPOTENT_REPLAY,
                        latest=partition_latest,
                    )
                if not _matches_expected_global(checked, latest):
                    return _conflict_receipt(latest, "authority_sequence_conflict")
                if not _matches_expected_partition(checked, partition_latest):
                    return _conflict_receipt(partition_latest, "partition_sequence_conflict")

                record = MonotonicCheckpointRecord.issue(
                    authority_id=checked.authority_id,
                    sequence=checked.expected_sequence + 1,
                    previous_record_sha256=checked.expected_record_sha256,
                    partition_key=checked.partition_key,
                    partition_sequence=checked.expected_partition_sequence + 1,
                    partition_record_sha256=checked.next_partition_record_sha256,
                    previous_partition_record_sha256=checked.expected_partition_record_sha256,
                )
                cursor.execute(
                    sql.SQL(
                        """
                        insert into {}.{}
                        (authority_id, sequence, previous_record_sha256,
                         partition_key, partition_sequence, partition_record_sha256,
                         previous_partition_record_sha256, record_sha256)
                        values (%s, %s, %s, %s, %s, %s, %s, %s)
                        """
                    ).format(
                        sql.Identifier(self.profile.schema_name),
                        sql.Identifier(_TABLE_NAME),
                    ),
                    (
                        record.authority_id,
                        record.sequence,
                        record.previous_record_sha256,
                        record.partition_key,
                        record.partition_sequence,
                        record.partition_record_sha256,
                        record.previous_partition_record_sha256,
                        record.record_sha256,
                    ),
                )
                return MonotonicCheckpointAppendReceipt(
                    status=MonotonicCheckpointAppendStatus.APPENDED,
                    latest=record,
                )
        except MonotonicCheckpointAuthorityError:
            raise
        except (_SecretResolutionError, psycopg.Error, TypeError, ValueError) as exc:
            raise MonotonicCheckpointAuthorityError(
                "monotonic_checkpoint_authority_append_failed"
            ) from exc

    def _read_latest(self, cursor: Any, authority_id: str) -> MonotonicCheckpointRecord | None:
        cursor.execute(
            sql.SQL(
                """
                select authority_id, sequence, previous_record_sha256,
                       partition_key, partition_sequence,
                       partition_record_sha256, previous_partition_record_sha256,
                       record_sha256
                from {}.{}
                where authority_id = %s
                order by sequence desc
                limit 1
                """
            ).format(
                sql.Identifier(self.profile.schema_name),
                sql.Identifier(_TABLE_NAME),
            ),
            (authority_id,),
        )
        return _record_from_row(cursor.fetchone())

    def _read_latest_for_partition(
        self,
        cursor: Any,
        authority_id: str,
        partition_key: str,
    ) -> MonotonicCheckpointRecord | None:
        cursor.execute(
            sql.SQL(
                """
                select authority_id, sequence, previous_record_sha256,
                       partition_key, partition_sequence,
                       partition_record_sha256, previous_partition_record_sha256,
                       record_sha256
                from {}.{}
                where authority_id = %s and partition_key = %s
                order by sequence desc
                limit 1
                """
            ).format(
                sql.Identifier(self.profile.schema_name),
                sql.Identifier(_TABLE_NAME),
            ),
            (authority_id, partition_key),
        )
        return _record_from_row(cursor.fetchone())

    def _verify_runtime_role(self, cursor: Any) -> None:
        cursor.execute(
            """
            select
                r.rolsuper,
                c.relkind,
                c.relowner = r.oid,
                pg_has_role(r.oid, c.relowner, 'USAGE'),
                n.nspowner = r.oid,
                pg_has_role(r.oid, n.nspowner, 'USAGE'),
                has_schema_privilege(r.oid, n.oid, 'CREATE'),
                has_table_privilege(r.oid, c.oid, 'SELECT'),
                has_table_privilege(r.oid, c.oid, 'INSERT'),
                has_table_privilege(r.oid, c.oid, 'UPDATE'),
                has_table_privilege(r.oid, c.oid, 'DELETE'),
                has_table_privilege(r.oid, c.oid, 'TRUNCATE')
            from pg_roles r
            join pg_namespace n on n.nspname = %s
            join pg_class c on c.relnamespace = n.oid and c.relname = %s
            where r.rolname = current_user
            """,
            (self.profile.schema_name, _TABLE_NAME),
        )
        row = cursor.fetchone()
        if row is None:
            raise MonotonicCheckpointAuthorityError(
                "monotonic_checkpoint_authority_table_missing"
            )
        (
            is_superuser,
            relation_kind,
            owns_table,
            member_of_table_owner,
            owns_schema,
            member_of_schema_owner,
            can_create_in_schema,
            can_select,
            can_insert,
            can_update,
            can_delete,
            can_truncate,
        ) = row
        if (
            is_superuser
            or relation_kind != "r"
            or owns_table
            or member_of_table_owner
            or owns_schema
            or member_of_schema_owner
            or can_create_in_schema
            or not can_select
            or not can_insert
            or can_update
            or can_delete
            or can_truncate
        ):
            raise MonotonicCheckpointAuthorityError(
                "monotonic_checkpoint_authority_privileges_invalid"
            )

    def _authorize(self, action: str, command: str) -> None:
        ticket = self.ticket
        if ticket is not None and ticket.authorization_ticket_id != self.profile.authorization_ref:
            ticket = None
        evaluation = evaluate_authorization_ticket_for_side_effect(
            ticket,
            action=action,
            target_environment=self.profile.target_environment,
            operator=self.operator,
            purpose=self.purpose,
            authoritative_refs=[self.profile.authorization_ref, self.profile.profile_id],
            runner_profile_ref=self.profile.profile_id,
            command=command,
            requested_resources={
                "max_storage_mb": self.profile.max_storage_mb,
            }
            if action == "storage.monotonic_checkpoint.append"
            else None,
        )
        self._authorization_receipts.record(evaluation.receipt)
        if evaluation.gate.status != GateStatus.PASS:
            raise MonotonicCheckpointAuthorityError(
                "monotonic_checkpoint_authorization_denied"
            )

    def _connect(self) -> Any:
        username_ref = self.profile.username_secret_ref
        password_ref = self.profile.password_secret_ref
        if username_ref is None or password_ref is None:
            raise _SecretResolutionError
        username = os.getenv(username_ref.env_var)
        password = os.getenv(password_ref.env_var)
        if not username or not password:
            raise _SecretResolutionError
        return self._connect_factory(
            self.profile.database_uri,
            user=username,
            password=password,
            sslmode=self.profile.ssl_mode,
            connect_timeout=self.profile.connect_timeout_seconds,
            options=f"-c statement_timeout={self.profile.statement_timeout_ms}",
            application_name="chem-compute-monotonic-checkpoint",
        )


class _SecretResolutionError(RuntimeError):
    pass


def postgresql_monotonic_checkpoint_migration() -> MetadataStoreMigration:
    """Return the table migration for separate administrator-controlled provisioning."""

    return MetadataStoreMigration(
        migration_id="chem_compute.monotonic_checkpoints.v1",
        target_version=1,
        apply_sql=(
            """
            create table {schema}.chem_compute_monotonic_checkpoints (
                authority_id text not null,
                sequence bigint not null check (sequence > 0),
                previous_record_sha256 text,
                partition_key text not null,
                partition_sequence bigint not null check (partition_sequence > 0),
                partition_record_sha256 text not null,
                previous_partition_record_sha256 text,
                record_sha256 text not null,
                primary key (authority_id, sequence),
                unique (authority_id, partition_key, partition_sequence),
                check (record_sha256 ~ '^[0-9a-f]{64}$'),
                check (partition_record_sha256 ~ '^[0-9a-f]{64}$')
            )
            """,
        ),
        rollback_sql=("drop table {schema}.chem_compute_monotonic_checkpoints",),
    )


def _record_from_row(row: tuple[Any, ...] | None) -> MonotonicCheckpointRecord | None:
    if row is None:
        return None
    return MonotonicCheckpointRecord(
        authority_id=str(row[0]),
        sequence=int(row[1]),
        previous_record_sha256=row[2],
        partition_key=str(row[3]),
        partition_sequence=int(row[4]),
        partition_record_sha256=str(row[5]),
        previous_partition_record_sha256=row[6],
        record_sha256=str(row[7]),
    )


def _lock_key(authority_id: str) -> int:
    return int.from_bytes(sha256(authority_id.encode("utf-8")).digest()[:8], "big", signed=True)


def _matches_expected_global(
    request: MonotonicCheckpointAppendRequest,
    current: MonotonicCheckpointRecord | None,
) -> bool:
    sequence = 0 if current is None else current.sequence
    digest = None if current is None else current.record_sha256
    return (request.expected_sequence, request.expected_record_sha256) == (sequence, digest)


def _matches_expected_partition(
    request: MonotonicCheckpointAppendRequest,
    current: MonotonicCheckpointRecord | None,
) -> bool:
    sequence = 0 if current is None else current.partition_sequence
    digest = None if current is None else current.partition_record_sha256
    return (request.expected_partition_sequence, request.expected_partition_record_sha256) == (
        sequence,
        digest,
    )


def _is_idempotent_retry(
    request: MonotonicCheckpointAppendRequest,
    current: MonotonicCheckpointRecord | None,
) -> bool:
    return (
        current is not None
        and current.authority_id == request.authority_id
        and current.partition_key == request.partition_key
        and current.partition_sequence == request.expected_partition_sequence + 1
        and current.partition_record_sha256 == request.next_partition_record_sha256
        and current.previous_partition_record_sha256
        == request.expected_partition_record_sha256
    )


def _conflict_receipt(
    latest: MonotonicCheckpointRecord | None,
    blocker: str,
) -> MonotonicCheckpointAppendReceipt:
    return MonotonicCheckpointAppendReceipt(
        status=MonotonicCheckpointAppendStatus.CONFLICT,
        latest=latest,
        blockers=(blocker,),
    )


__all__ = [
    "MonotonicCheckpointAuthorityError",
    "PostgresqlMonotonicCheckpointStore",
    "postgresql_monotonic_checkpoint_migration",
]
