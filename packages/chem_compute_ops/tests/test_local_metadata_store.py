from __future__ import annotations

import sqlite3
from pathlib import Path

from chem_compute_core import (
    MetadataStoreMigration,
    MetadataStoreRecord,
    MetadataStoreTransactionRequest,
    build_local_metadata_store_profile,
)
from chem_compute_ops import (
    apply_local_metadata_migrations,
    read_local_metadata_record,
    rollback_local_metadata_migrations,
    write_local_metadata_records,
)


def test_missing_metadata_read_does_not_create_directory_or_database(tmp_path):
    destination = tmp_path / "missing"
    profile = build_local_metadata_store_profile(
        profile_id="metadata.read-only",
        database_path=str(destination / "state.sqlite3"),
        authorization_ref="authorization.fixture",
        max_storage_mb=1,
    )
    assert read_local_metadata_record(profile, "missing") is None
    assert not destination.exists()


def test_local_metadata_store_migrates_writes_and_rolls_back(tmp_path: Path) -> None:
    profile = _profile(tmp_path)
    migration = _records_migration()

    migration_receipt = apply_local_metadata_migrations(profile, (migration,))

    assert migration_receipt.status == "applied"
    assert migration_receipt.applied_versions == (1,)
    assert migration_receipt.shared_infrastructure_touched is False

    transaction_receipt = write_local_metadata_records(
        MetadataStoreTransactionRequest(
            transaction_id="txn.metadata.write.001",
            profile=profile,
            records=(
                MetadataStoreRecord(
                    record_id="mission.alpha",
                    record_type="mission_state",
                    payload={"state": "created"},
                    authoritative_refs=("mission.alpha",),
                    artifact_receipt_refs=("artifact.mission.alpha.log",),
                    idempotency_key="mission.alpha:created",
                ),
            ),
        )
    )

    assert transaction_receipt.status == "committed"
    assert transaction_receipt.record_ids == ("mission.alpha",)
    record = read_local_metadata_record(profile, "mission.alpha")
    assert record is not None
    assert record.payload == {"state": "created"}
    assert record.authoritative_refs == ("mission.alpha",)

    rollback_receipt = rollback_local_metadata_migrations(
        profile,
        (migration,),
        target_version=0,
    )

    assert rollback_receipt.status == "rolled_back"
    assert rollback_receipt.rolled_back_versions == (1,)
    assert _table_exists(tmp_path / "metadata.sqlite", "metadata_records") is False


def test_local_metadata_store_transaction_failure_rolls_back_batch(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    apply_local_metadata_migrations(profile, (_records_migration(),))
    write_local_metadata_records(
        MetadataStoreTransactionRequest(
            transaction_id="txn.metadata.seed",
            profile=profile,
            records=(
                MetadataStoreRecord(
                    record_id="mission.existing",
                    record_type="mission_state",
                    payload={"state": "created"},
                    authoritative_refs=("mission.existing",),
                    idempotency_key="mission.existing:created",
                ),
            ),
        )
    )

    failed = write_local_metadata_records(
        MetadataStoreTransactionRequest(
            transaction_id="txn.metadata.rollback",
            profile=profile,
            records=(
                MetadataStoreRecord(
                    record_id="mission.new",
                    record_type="mission_state",
                    payload={"state": "created"},
                    authoritative_refs=("mission.new",),
                    idempotency_key="mission.new:created",
                ),
                MetadataStoreRecord(
                    record_id="mission.existing",
                    record_type="mission_state",
                    payload={"state": "duplicate"},
                    authoritative_refs=("mission.existing",),
                    idempotency_key="mission.existing:duplicate",
                ),
            ),
        )
    )

    assert failed.status == "failed"
    assert failed.failure_class == "sqlite_integrity_error"
    assert read_local_metadata_record(profile, "mission.new") is None
    assert read_local_metadata_record(profile, "mission.existing").payload == {
        "state": "created",
    }


def _profile(tmp_path: Path):
    return build_local_metadata_store_profile(
        profile_id="metadata.local.sys-t0063",
        database_path=str(tmp_path / "metadata.sqlite"),
        authorization_ref="auth.sys-t0063-local-metadata-store-20260712",
    )


def _records_migration() -> MetadataStoreMigration:
    return MetadataStoreMigration(
        migration_id="metadata.0001.records",
        target_version=1,
        apply_sql=(
            """
            create table metadata_records (
                record_id text primary key,
                record_type text not null,
                payload_json text not null,
                authoritative_refs_json text not null,
                artifact_receipt_refs_json text not null,
                idempotency_key text not null,
                created_at text not null
            )
            """,
        ),
        rollback_sql=("drop table metadata_records",),
    )


def _table_exists(database_path: Path, table_name: str) -> bool:
    with sqlite3.connect(database_path) as connection:
        row = connection.execute(
            "select name from sqlite_master where type = 'table' and name = ?",
            (table_name,),
        ).fetchone()
    return row is not None
