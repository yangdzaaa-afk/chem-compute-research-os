from __future__ import annotations

import pytest

from chem_compute_core import (
    MetadataStoreBackend,
    MetadataStoreMigration,
    MetadataStoreMigrationPlan,
    MetadataStoreProfile,
    StoragePlane,
    build_local_metadata_store_profile,
)


def test_local_metadata_store_profile_blocks_shared_infrastructure() -> None:
    profile = build_local_metadata_store_profile(
        profile_id="metadata.local.sys-t0063",
        database_path="local-metadata.sqlite",
        authorization_ref="auth.sys-t0063-local-metadata-store-20260712",
    )

    assert profile.backend == MetadataStoreBackend.LOCAL_SQLITE
    assert profile.storage_plane == StoragePlane.POSTGRESQL
    assert profile.local_only is True
    assert profile.shared_infrastructure_allowed is False
    assert profile.persistent_write_scope == "local_sqlite_only"
    assert profile.authorization_ref == "auth.sys-t0063-local-metadata-store-20260712"

    with pytest.raises(ValueError, match="local sqlite profiles require sqlite"):
        MetadataStoreProfile(
            profile_id="metadata.bad.uri",
            backend=MetadataStoreBackend.LOCAL_SQLITE,
            database_uri="postgresql://shared-prod/chem_compute",
            authorization_ref="auth.sys-t0063-local-metadata-store-20260712",
        )

    with pytest.raises(ValueError, match="local metadata profiles cannot allow shared"):
        MetadataStoreProfile(
            profile_id="metadata.bad.shared",
            backend=MetadataStoreBackend.LOCAL_SQLITE,
            database_uri="sqlite:///local-metadata.sqlite",
            authorization_ref="auth.sys-t0063-local-metadata-store-20260712",
            shared_infrastructure_allowed=True,
        )


def test_metadata_migration_plan_requires_rollback_and_local_profile() -> None:
    profile = build_local_metadata_store_profile(
        profile_id="metadata.local.sys-t0063",
        database_path="local-metadata.sqlite",
        authorization_ref="auth.sys-t0063-local-metadata-store-20260712",
    )
    migration = MetadataStoreMigration(
        migration_id="metadata.0001.records",
        target_version=1,
        apply_sql=(
            "create table metadata_records (record_id text primary key, payload_json text not null)",
        ),
        rollback_sql=("drop table metadata_records",),
    )

    plan = MetadataStoreMigrationPlan(profile=profile, migrations=(migration,))

    assert plan.target_version == 1
    assert plan.rollback_supported is True
    assert plan.shared_infrastructure_touched is False
    assert plan.replay_is_authority is False

    with pytest.raises(ValueError, match="rollback_sql"):
        MetadataStoreMigration(
            migration_id="metadata.bad.no-rollback",
            target_version=2,
            apply_sql=("create table missing_rollback (id text primary key)",),
            rollback_sql=(),
        )
