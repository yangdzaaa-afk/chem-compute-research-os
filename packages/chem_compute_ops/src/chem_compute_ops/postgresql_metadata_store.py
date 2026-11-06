from __future__ import annotations

import json
import os
from collections.abc import Callable
from hashlib import sha256
from typing import Any

import psycopg
from chem_compute_core.authorization import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationReceiptJournal,
    AuthorizationTicketModel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import DomainRef, GateStatus
from psycopg import sql

from chem_compute_core import (
    MetadataStoreBackend,
    MetadataStoreMigration,
    MetadataStoreMigrationPlan,
    MetadataStoreMigrationRunReceipt,
    MetadataStoreProfile,
    MetadataStoreRecord,
    MetadataStoreRollbackReceipt,
    MetadataStoreTransactionReceipt,
    MetadataStoreTransactionRequest,
)

_MIGRATION_TABLE = "chem_compute_schema_migrations"
_ConnectFactory = Callable[..., Any]


class _SecretResolutionError(ValueError):
    pass


class PostgresqlMetadataStoreAdapter:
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
            raise ValueError("PostgreSQL metadata adapter requires a PostgreSQL profile")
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

    def authorization_receipt_refs(self) -> list[DomainRef]:
        return self._authorization_receipts.refs()

    def apply_migrations(
        self,
        migrations: tuple[MetadataStoreMigration, ...],
    ) -> MetadataStoreMigrationRunReceipt:
        plan = MetadataStoreMigrationPlan(profile=self.profile, migrations=migrations)
        command = f"metadata.migrate:{self.profile.profile_id}:{plan.target_version}"
        authorized, authorization_ref = self._authorize(
            action="storage.metadata.migrate",
            command=command,
            authoritative_refs=[
                self.profile.authorization_ref,
                self.profile.profile_id,
                *(migration.migration_id for migration in migrations),
            ],
            include_storage_budget=True,
        )
        if not authorized:
            return self._migration_receipt(
                status="blocked",
                authorization_ref=authorization_ref,
                failure_class="authorization_denied",
            )

        connection_attempted = False
        failed_migration_id: str | None = None
        applied_versions: list[int] = []
        try:
            connection_kwargs = self._connection_kwargs()
            connection_attempted = True
            with (
                self._connect_factory(
                    self.profile.database_uri,
                    **connection_kwargs,
                ) as connection,
                connection.cursor() as cursor,
            ):
                self._ensure_migration_storage(cursor)
                existing = self._migration_history(cursor)
                for migration in migrations:
                    failed_migration_id = migration.migration_id
                    migration_digest = _migration_digest(migration)
                    recorded = existing.get(migration.target_version)
                    if recorded is not None:
                        if recorded != (migration.migration_id, migration_digest):
                            connection.rollback()
                            return self._migration_receipt(
                                status="failed",
                                authorization_ref=authorization_ref,
                                failure_class="migration_history_conflict",
                                failed_migration_id=migration.migration_id,
                                connection_attempted=True,
                                migration_history_sha256=_history_digest(existing),
                            )
                        continue
                    for statement in migration.apply_sql:
                        cursor.execute(self._schema_sql(statement))
                    cursor.execute(
                        sql.SQL(
                            """
                                insert into {}.{}
                                (target_version, migration_id, content_sha256, applied_at)
                                values (%s, %s, %s, now())
                                """
                        ).format(
                            sql.Identifier(self.profile.schema_name),
                            sql.Identifier(_MIGRATION_TABLE),
                        ),
                        (
                            migration.target_version,
                            migration.migration_id,
                            migration_digest,
                        ),
                    )
                    existing[migration.target_version] = (
                        migration.migration_id,
                        migration_digest,
                    )
                    applied_versions.append(migration.target_version)
        except _SecretResolutionError:
            return self._migration_receipt(
                status="failed",
                authorization_ref=authorization_ref,
                failure_class="secret_resolution_failed",
            )
        except psycopg.Error:
            return self._migration_receipt(
                status="failed",
                authorization_ref=authorization_ref,
                failure_class="postgresql_operational_error",
                failed_migration_id=failed_migration_id,
                connection_attempted=connection_attempted,
            )

        return self._migration_receipt(
            status="applied",
            authorization_ref=authorization_ref,
            applied_versions=tuple(applied_versions),
            connection_attempted=True,
            database_write_performed=bool(applied_versions),
            idempotent_replay=not applied_versions,
            migration_history_sha256=_history_digest(existing),
        )

    def rollback_migrations(
        self,
        migrations: tuple[MetadataStoreMigration, ...],
        *,
        target_version: int,
    ) -> MetadataStoreRollbackReceipt:
        if target_version < 0:
            raise ValueError("metadata rollback target_version cannot be negative")
        MetadataStoreMigrationPlan(profile=self.profile, migrations=migrations)
        command = f"metadata.rollback:{self.profile.profile_id}:{target_version}"
        authorized, authorization_ref = self._authorize(
            action="storage.metadata.rollback",
            command=command,
            authoritative_refs=[
                self.profile.authorization_ref,
                self.profile.profile_id,
                *(migration.migration_id for migration in migrations),
            ],
            include_storage_budget=True,
        )
        if not authorized:
            return self._rollback_receipt(
                status="blocked",
                authorization_ref=authorization_ref,
                failure_class="authorization_denied",
            )

        migration_by_version = {migration.target_version: migration for migration in migrations}
        connection_attempted = False
        failed_migration_id: str | None = None
        rolled_back_versions: list[int] = []
        history: dict[int, tuple[str, str]] = {}
        try:
            connection_kwargs = self._connection_kwargs()
            connection_attempted = True
            with (
                self._connect_factory(
                    self.profile.database_uri,
                    **connection_kwargs,
                ) as connection,
                connection.cursor() as cursor,
            ):
                if not self._migration_storage_exists(cursor):
                    return self._rollback_receipt(
                        status="rolled_back",
                        authorization_ref=authorization_ref,
                        connection_attempted=True,
                        migration_history_sha256=_history_digest({}),
                    )
                history = self._migration_history(cursor)
                versions = sorted(
                    (version for version in history if version > target_version),
                    reverse=True,
                )
                for version in versions:
                    migration = migration_by_version.get(version)
                    if migration is None:
                        connection.rollback()
                        return self._rollback_receipt(
                            status="failed",
                            authorization_ref=authorization_ref,
                            failure_class="missing_rollback_migration",
                            connection_attempted=True,
                            migration_history_sha256=_history_digest(history),
                        )
                    failed_migration_id = migration.migration_id
                    if history[version] != (
                        migration.migration_id,
                        _migration_digest(migration),
                    ):
                        connection.rollback()
                        return self._rollback_receipt(
                            status="failed",
                            authorization_ref=authorization_ref,
                            failure_class="migration_history_conflict",
                            failed_migration_id=migration.migration_id,
                            connection_attempted=True,
                            migration_history_sha256=_history_digest(history),
                        )
                    for statement in migration.rollback_sql:
                        cursor.execute(self._schema_sql(statement))
                    cursor.execute(
                        sql.SQL("delete from {}.{} where target_version = %s").format(
                            sql.Identifier(self.profile.schema_name),
                            sql.Identifier(_MIGRATION_TABLE),
                        ),
                        (version,),
                    )
                    del history[version]
                    rolled_back_versions.append(version)
        except _SecretResolutionError:
            return self._rollback_receipt(
                status="failed",
                authorization_ref=authorization_ref,
                failure_class="secret_resolution_failed",
            )
        except psycopg.Error:
            return self._rollback_receipt(
                status="failed",
                authorization_ref=authorization_ref,
                failure_class="postgresql_operational_error",
                failed_migration_id=failed_migration_id,
                connection_attempted=connection_attempted,
            )

        return self._rollback_receipt(
            status="rolled_back",
            authorization_ref=authorization_ref,
            rolled_back_versions=tuple(rolled_back_versions),
            connection_attempted=True,
            database_write_performed=bool(rolled_back_versions),
            migration_history_sha256=_history_digest(history),
        )

    def write_records(
        self,
        request: MetadataStoreTransactionRequest,
    ) -> MetadataStoreTransactionReceipt:
        if request.profile != self.profile:
            raise ValueError("metadata transaction profile must match the adapter profile")
        command = f"metadata.write:{self.profile.profile_id}:{request.transaction_id}"
        authorized, authorization_ref = self._authorize(
            action="storage.metadata.write",
            command=command,
            authoritative_refs=[
                self.profile.authorization_ref,
                self.profile.profile_id,
                request.transaction_id,
                *(record.record_id for record in request.records),
            ],
            include_storage_budget=True,
        )
        if not authorized:
            return self._transaction_receipt(
                request,
                status="blocked",
                authorization_ref=authorization_ref,
                failure_class="authorization_denied",
            )

        connection_attempted = False
        try:
            connection_kwargs = self._connection_kwargs()
            connection_attempted = True
            with (
                self._connect_factory(
                    self.profile.database_uri,
                    **connection_kwargs,
                ) as connection,
                connection.cursor() as cursor,
            ):
                query = sql.SQL(
                    """
                        insert into {}.metadata_records
                        (
                            record_id,
                            record_type,
                            payload_json,
                            authoritative_refs_json,
                            artifact_receipt_refs_json,
                            idempotency_key
                        )
                        values (%s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s)
                        """
                ).format(sql.Identifier(self.profile.schema_name))
                for record in request.records:
                    cursor.execute(
                        query,
                        (
                            record.record_id,
                            record.record_type,
                            _canonical_json(record.payload),
                            _canonical_json(record.authoritative_refs),
                            _canonical_json(record.artifact_receipt_refs),
                            record.idempotency_key,
                        ),
                    )
        except _SecretResolutionError:
            return self._transaction_receipt(
                request,
                status="failed",
                authorization_ref=authorization_ref,
                failure_class="secret_resolution_failed",
            )
        except psycopg.IntegrityError:
            return self._transaction_receipt(
                request,
                status="failed",
                authorization_ref=authorization_ref,
                failure_class="postgresql_integrity_error",
                connection_attempted=connection_attempted,
            )
        except psycopg.Error:
            return self._transaction_receipt(
                request,
                status="failed",
                authorization_ref=authorization_ref,
                failure_class="postgresql_operational_error",
                connection_attempted=connection_attempted,
            )

        return self._transaction_receipt(
            request,
            status="committed",
            authorization_ref=authorization_ref,
            record_ids=tuple(record.record_id for record in request.records),
            connection_attempted=True,
            database_write_performed=True,
        )

    def read_record(self, record_id: str) -> MetadataStoreRecord | None:
        command = f"metadata.read:{self.profile.profile_id}:{record_id}"
        authorized, _ = self._authorize(
            action="storage.metadata.read",
            command=command,
            authoritative_refs=[
                self.profile.authorization_ref,
                self.profile.profile_id,
                record_id,
            ],
            include_storage_budget=False,
        )
        if not authorized:
            return None
        try:
            connection_kwargs = self._connection_kwargs()
            with (
                self._connect_factory(
                    self.profile.database_uri,
                    **connection_kwargs,
                ) as connection,
                connection.cursor() as cursor,
            ):
                cursor.execute(
                    sql.SQL(
                        """
                            select
                                record_id,
                                record_type,
                                payload_json,
                                authoritative_refs_json,
                                artifact_receipt_refs_json,
                                idempotency_key
                            from {}.metadata_records
                            where record_id = %s
                            """
                    ).format(sql.Identifier(self.profile.schema_name)),
                    (record_id,),
                )
                row = cursor.fetchone()
        except (_SecretResolutionError, psycopg.Error):
            return None
        if row is None:
            return None
        return MetadataStoreRecord(
            record_id=row[0],
            record_type=row[1],
            payload=_json_object(row[2]),
            authoritative_refs=tuple(_json_array(row[3])),
            artifact_receipt_refs=tuple(_json_array(row[4])),
            idempotency_key=row[5],
        )

    def _authorize(
        self,
        *,
        action: str,
        command: str,
        authoritative_refs: list[str],
        include_storage_budget: bool,
    ) -> tuple[bool, DomainRef]:
        ticket = self.ticket
        if ticket is not None and ticket.authorization_ticket_id != self.profile.authorization_ref:
            ticket = None
        evaluation = evaluate_authorization_ticket_for_side_effect(
            ticket,
            action=action,
            target_environment=self.profile.target_environment,
            operator=self.operator,
            purpose=self.purpose,
            authoritative_refs=authoritative_refs,
            runner_profile_ref=self.profile.profile_id,
            command=command,
            requested_resources=(
                {"max_storage_mb": self.profile.max_storage_mb} if include_storage_budget else None
            ),
        )
        receipt_ref = self._authorization_receipts.record(evaluation.receipt)
        return evaluation.gate.status == GateStatus.PASS, receipt_ref

    def _connection_kwargs(self) -> dict[str, Any]:
        username_ref = self.profile.username_secret_ref
        password_ref = self.profile.password_secret_ref
        if username_ref is None or password_ref is None:
            raise _SecretResolutionError("PostgreSQL profile is missing credential refs")
        username = os.getenv(username_ref.env_var)
        password = os.getenv(password_ref.env_var)
        if not username or not password:
            raise _SecretResolutionError("PostgreSQL credential environment variables are missing")
        return {
            "user": username,
            "password": password,
            "sslmode": self.profile.ssl_mode,
            "connect_timeout": self.profile.connect_timeout_seconds,
            "options": f"-c statement_timeout={self.profile.statement_timeout_ms}",
            "application_name": "chem-compute-metadata-store",
        }

    def _ensure_migration_storage(self, cursor: Any) -> None:
        cursor.execute(
            sql.SQL("create schema if not exists {}").format(
                sql.Identifier(self.profile.schema_name)
            )
        )
        cursor.execute(
            sql.SQL(
                """
                create table if not exists {}.{} (
                    target_version integer primary key,
                    migration_id text not null,
                    content_sha256 text not null,
                    applied_at timestamptz not null
                )
                """
            ).format(
                sql.Identifier(self.profile.schema_name),
                sql.Identifier(_MIGRATION_TABLE),
            )
        )

    def _migration_storage_exists(self, cursor: Any) -> bool:
        cursor.execute(
            "select to_regclass(%s)",
            (f"{self.profile.schema_name}.{_MIGRATION_TABLE}",),
        )
        row = cursor.fetchone()
        return row is not None and row[0] is not None

    def _migration_history(
        self,
        cursor: Any,
    ) -> dict[int, tuple[str, str]]:
        cursor.execute(
            sql.SQL(
                """
                select target_version, migration_id, content_sha256
                from {}.{}
                order by target_version
                """
            ).format(
                sql.Identifier(self.profile.schema_name),
                sql.Identifier(_MIGRATION_TABLE),
            )
        )
        return {int(row[0]): (str(row[1]), str(row[2])) for row in cursor.fetchall()}

    def _schema_sql(self, statement: str) -> sql.Composed:
        return sql.SQL(statement).format(schema=sql.Identifier(self.profile.schema_name))

    def _migration_receipt(
        self,
        *,
        status: str,
        authorization_ref: DomainRef,
        applied_versions: tuple[int, ...] = (),
        failed_migration_id: str | None = None,
        failure_class: str | None = None,
        connection_attempted: bool = False,
        database_write_performed: bool = False,
        idempotent_replay: bool = False,
        migration_history_sha256: str | None = None,
    ) -> MetadataStoreMigrationRunReceipt:
        return MetadataStoreMigrationRunReceipt(
            profile_id=self.profile.profile_id,
            database_uri=self.profile.database_uri,
            status=status,
            applied_versions=applied_versions,
            failed_migration_id=failed_migration_id,
            failure_class=failure_class,
            shared_infrastructure_touched=self.profile.shared_infrastructure_allowed,
            persistent_write_scope=self.profile.persistent_write_scope,
            schema_name=self.profile.schema_name,
            target_environment=self.profile.target_environment,
            authorization_receipt_ref=authorization_ref,
            connection_attempted=connection_attempted,
            database_write_performed=database_write_performed,
            idempotent_replay=idempotent_replay,
            migration_history_sha256=migration_history_sha256,
        )

    def _rollback_receipt(
        self,
        *,
        status: str,
        authorization_ref: DomainRef,
        rolled_back_versions: tuple[int, ...] = (),
        failed_migration_id: str | None = None,
        failure_class: str | None = None,
        connection_attempted: bool = False,
        database_write_performed: bool = False,
        migration_history_sha256: str | None = None,
    ) -> MetadataStoreRollbackReceipt:
        return MetadataStoreRollbackReceipt(
            profile_id=self.profile.profile_id,
            database_uri=self.profile.database_uri,
            status=status,
            rolled_back_versions=rolled_back_versions,
            failed_migration_id=failed_migration_id,
            failure_class=failure_class,
            shared_infrastructure_touched=self.profile.shared_infrastructure_allowed,
            persistent_write_scope=self.profile.persistent_write_scope,
            schema_name=self.profile.schema_name,
            target_environment=self.profile.target_environment,
            authorization_receipt_ref=authorization_ref,
            connection_attempted=connection_attempted,
            database_write_performed=database_write_performed,
            migration_history_sha256=migration_history_sha256,
        )

    def _transaction_receipt(
        self,
        request: MetadataStoreTransactionRequest,
        *,
        status: str,
        authorization_ref: DomainRef,
        record_ids: tuple[str, ...] = (),
        failure_class: str | None = None,
        connection_attempted: bool = False,
        database_write_performed: bool = False,
    ) -> MetadataStoreTransactionReceipt:
        return MetadataStoreTransactionReceipt(
            transaction_id=request.transaction_id,
            profile_id=self.profile.profile_id,
            status=status,
            record_ids=record_ids,
            failure_class=failure_class,
            shared_infrastructure_touched=self.profile.shared_infrastructure_allowed,
            persistent_write_scope=self.profile.persistent_write_scope,
            database_uri=self.profile.database_uri,
            schema_name=self.profile.schema_name,
            target_environment=self.profile.target_environment,
            authorization_receipt_ref=authorization_ref,
            connection_attempted=connection_attempted,
            database_write_performed=database_write_performed,
        )


def _migration_digest(migration: MetadataStoreMigration) -> str:
    return sha256(_canonical_json(migration.model_dump(mode="json")).encode("utf-8")).hexdigest()


def _history_digest(history: dict[int, tuple[str, str]]) -> str:
    payload = [
        {
            "target_version": version,
            "migration_id": history[version][0],
            "content_sha256": history[version][1],
        }
        for version in sorted(history)
    ]
    return sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _canonical_json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


def _json_object(value: object) -> dict[str, Any]:
    decoded = json.loads(value) if isinstance(value, str) else value
    if not isinstance(decoded, dict):
        raise ValueError("metadata record payload must decode to an object")
    return decoded


def _json_array(value: object) -> list[str]:
    decoded = json.loads(value) if isinstance(value, str) else value
    if not isinstance(decoded, list) or any(not isinstance(item, str) for item in decoded):
        raise ValueError("metadata record refs must decode to a string array")
    return decoded
