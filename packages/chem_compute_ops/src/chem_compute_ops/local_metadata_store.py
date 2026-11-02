from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from chem_compute_core import (
    MetadataStoreBackend,
    MetadataStoreMigration,
    MetadataStoreMigrationRunReceipt,
    MetadataStoreProfile,
    MetadataStoreRecord,
    MetadataStoreRollbackReceipt,
    MetadataStoreTransactionReceipt,
    MetadataStoreTransactionRequest,
)

_MIGRATION_TABLE_SQL = """
create table if not exists chem_compute_schema_migrations (
    target_version integer primary key,
    migration_id text not null,
    applied_at text not null
)
"""


def apply_local_metadata_migrations(
    profile: MetadataStoreProfile,
    migrations: tuple[MetadataStoreMigration, ...],
) -> MetadataStoreMigrationRunReceipt:
    database_path = _local_sqlite_path(profile)
    applied_versions: list[int] = []
    failed_migration_id: str | None = None
    failure_class: str | None = None

    try:
        with sqlite3.connect(database_path) as connection:
            connection.execute(_MIGRATION_TABLE_SQL)
            existing_versions = {
                row[0]
                for row in connection.execute(
                    "select target_version from chem_compute_schema_migrations"
                ).fetchall()
            }
            for migration in sorted(migrations, key=lambda item: item.target_version):
                if migration.target_version in existing_versions:
                    continue
                failed_migration_id = migration.migration_id
                with connection:
                    for statement in migration.apply_sql:
                        connection.execute(statement)
                    connection.execute(
                        """
                        insert into chem_compute_schema_migrations
                        (target_version, migration_id, applied_at)
                        values (?, ?, ?)
                        """,
                        (
                            migration.target_version,
                            migration.migration_id,
                            _now_iso(),
                        ),
                    )
                applied_versions.append(migration.target_version)
    except sqlite3.IntegrityError:
        failure_class = "sqlite_integrity_error"
    except sqlite3.Error:
        failure_class = "sqlite_operational_error"

    return MetadataStoreMigrationRunReceipt(
        profile_id=profile.profile_id,
        database_uri=profile.database_uri,
        status="failed" if failure_class else "applied",
        applied_versions=tuple(applied_versions),
        failed_migration_id=failed_migration_id if failure_class else None,
        failure_class=failure_class,
    )


def rollback_local_metadata_migrations(
    profile: MetadataStoreProfile,
    migrations: tuple[MetadataStoreMigration, ...],
    *,
    target_version: int,
) -> MetadataStoreRollbackReceipt:
    database_path = _local_sqlite_path(profile)
    migration_by_version = {migration.target_version: migration for migration in migrations}
    rolled_back_versions: list[int] = []
    failed_migration_id: str | None = None
    failure_class: str | None = None

    try:
        with sqlite3.connect(database_path) as connection:
            connection.execute(_MIGRATION_TABLE_SQL)
            applied_versions = [
                row[0]
                for row in connection.execute(
                    """
                    select target_version from chem_compute_schema_migrations
                    where target_version > ?
                    order by target_version desc
                    """,
                    (target_version,),
                ).fetchall()
            ]
            for version in applied_versions:
                migration = migration_by_version[version]
                failed_migration_id = migration.migration_id
                with connection:
                    for statement in migration.rollback_sql:
                        connection.execute(statement)
                    connection.execute(
                        """
                        delete from chem_compute_schema_migrations
                        where target_version = ?
                        """,
                        (version,),
                    )
                rolled_back_versions.append(version)
    except KeyError:
        failure_class = "missing_rollback_migration"
    except sqlite3.IntegrityError:
        failure_class = "sqlite_integrity_error"
    except sqlite3.Error:
        failure_class = "sqlite_operational_error"

    return MetadataStoreRollbackReceipt(
        profile_id=profile.profile_id,
        database_uri=profile.database_uri,
        status="failed" if failure_class else "rolled_back",
        rolled_back_versions=tuple(rolled_back_versions),
        failed_migration_id=failed_migration_id if failure_class else None,
        failure_class=failure_class,
    )


def write_local_metadata_records(
    request: MetadataStoreTransactionRequest,
) -> MetadataStoreTransactionReceipt:
    database_path = _local_sqlite_path(request.profile)
    record_ids = tuple(record.record_id for record in request.records)
    failure_class: str | None = None

    try:
        with sqlite3.connect(database_path) as connection, connection:
            for record in request.records:
                connection.execute(
                    """
                        insert into metadata_records
                        (
                            record_id,
                            record_type,
                            payload_json,
                            authoritative_refs_json,
                            artifact_receipt_refs_json,
                            idempotency_key,
                            created_at
                        )
                        values (?, ?, ?, ?, ?, ?, ?)
                        """,
                    (
                        record.record_id,
                        record.record_type,
                        json.dumps(record.payload, sort_keys=True),
                        json.dumps(record.authoritative_refs),
                        json.dumps(record.artifact_receipt_refs),
                        record.idempotency_key,
                        _now_iso(),
                    ),
                )
    except sqlite3.IntegrityError:
        failure_class = "sqlite_integrity_error"
    except sqlite3.Error:
        failure_class = "sqlite_operational_error"

    return MetadataStoreTransactionReceipt(
        transaction_id=request.transaction_id,
        profile_id=request.profile.profile_id,
        status="failed" if failure_class else "committed",
        record_ids=() if failure_class else record_ids,
        failure_class=failure_class,
    )


def read_local_metadata_record(
    profile: MetadataStoreProfile,
    record_id: str,
) -> MetadataStoreRecord | None:
    database_path = _local_sqlite_path(profile, create_parent=False)
    try:
        with sqlite3.connect(
            database_path.absolute().as_uri() + "?mode=ro", uri=True
        ) as connection:
            row = connection.execute(
                """
                select
                    record_id,
                    record_type,
                    payload_json,
                    authoritative_refs_json,
                    artifact_receipt_refs_json,
                    idempotency_key
                from metadata_records
                where record_id = ?
                """,
                (record_id,),
            ).fetchone()
    except sqlite3.Error:
        return None
    if row is None:
        return None
    return MetadataStoreRecord(
        record_id=row[0],
        record_type=row[1],
        payload=json.loads(row[2]),
        authoritative_refs=tuple(json.loads(row[3])),
        artifact_receipt_refs=tuple(json.loads(row[4])),
        idempotency_key=row[5],
    )


def _local_sqlite_path(profile: MetadataStoreProfile, *, create_parent: bool = True) -> Path:
    if profile.backend != MetadataStoreBackend.LOCAL_SQLITE:
        raise ValueError("local metadata store requires local sqlite profile")
    path = Path(profile.database_uri.removeprefix("sqlite:///"))
    if create_parent and path.parent != Path("."):
        path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()
