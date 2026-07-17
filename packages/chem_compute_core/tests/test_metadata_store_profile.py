from __future__ import annotations

import pytest
from chem_compute_core.contracts import SecretRef, SecretScope

from chem_compute_core import (
    MetadataStoreBackend,
    MetadataStoreMigration,
    MetadataStoreMigrationPlan,
    MetadataStoreProfile,
    MetadataStoreTransactionRequest,
    SideEffectLevel,
    StoragePlane,
    build_local_metadata_store_profile,
    build_postgresql_metadata_store_profile,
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


def test_postgresql_metadata_profile_binds_secrets_schema_and_side_effect_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    password = "prom-t0025-database-password"
    monkeypatch.setenv("CHEM_COMPUTE_TEST_POSTGRES_PASSWORD", password)
    profile = _postgresql_profile()

    assert profile.backend == MetadataStoreBackend.POSTGRESQL
    assert profile.database_uri == "postgresql://127.0.0.1:55425/chem_compute_prom_t0025"
    assert profile.schema_name == "prom_t0025_v1"
    assert profile.target_environment == "database:postgresql:prom-t0025-v1"
    assert profile.local_only is False
    assert profile.shared_infrastructure_allowed is False
    assert profile.persistent_write_scope == "postgresql_schema_only"
    assert profile.requested_side_effect_level == SideEffectLevel.P4
    assert profile.username_secret_ref is not None
    assert profile.password_secret_ref is not None
    assert profile.username_secret_ref.secret_value is None
    assert profile.password_secret_ref.secret_value is None
    serialized = profile.model_dump_json()
    assert password not in serialized

    with pytest.raises(ValueError, match="must not embed credentials"):
        build_postgresql_metadata_store_profile(
            profile_id="metadata.postgresql.bad.credentials",
            database_uri="postgresql://user:secret@127.0.0.1:55425/chem_compute",
            authorization_ref="auth.prom-t0025",
            target_environment="database:postgresql:prom-t0025-v1",
            schema_name="prom_t0025_v1",
            username_secret_ref=_secret("user", "CHEM_COMPUTE_TEST_POSTGRES_USER"),
            password_secret_ref=_secret("password", "CHEM_COMPUTE_TEST_POSTGRES_PASSWORD"),
        )
    with pytest.raises(ValueError, match="safe schema name"):
        _postgresql_profile(schema_name="unsafe; drop schema public")
    with pytest.raises(ValueError, match="verify-full"):
        _postgresql_profile(
            shared_infrastructure_allowed=True,
            ssl_mode="disable",
        )


def test_postgresql_migration_plan_and_transaction_remain_schema_scoped() -> None:
    profile = _postgresql_profile()
    migration = MetadataStoreMigration(
        migration_id="metadata.postgresql.0001.records",
        target_version=1,
        apply_sql=("create table {schema}.metadata_records (record_id text primary key)",),
        rollback_sql=("drop table {schema}.metadata_records",),
    )

    plan = MetadataStoreMigrationPlan(profile=profile, migrations=(migration,))
    request = MetadataStoreTransactionRequest(
        transaction_id="txn.prom-t0025.contract",
        profile=profile,
        records=(
            {
                "record_id": "mission.prom-t0025",
                "record_type": "mission_state",
                "payload": {"state": "created"},
                "authoritative_refs": ("mission.prom-t0025",),
                "idempotency_key": "mission.prom-t0025:created",
            },
        ),
        requested_side_effect_level=SideEffectLevel.P4,
    )

    assert plan.target_version == 1
    assert plan.rollback_supported is True
    assert plan.shared_infrastructure_touched is False
    assert request.profile.schema_name == "prom_t0025_v1"

    with pytest.raises(ValueError, match=r"schema.*placeholder"):
        MetadataStoreMigrationPlan(
            profile=profile,
            migrations=(
                MetadataStoreMigration(
                    migration_id="metadata.postgresql.bad.unscoped",
                    target_version=2,
                    apply_sql=("create table public.bad (id text)",),
                    rollback_sql=("drop table public.bad",),
                ),
            ),
        )


def _postgresql_profile(**updates: object) -> MetadataStoreProfile:
    values: dict[str, object] = {
        "profile_id": "metadata.postgresql.prom-t0025-v1",
        "database_uri": "postgresql://127.0.0.1:55425/chem_compute_prom_t0025",
        "authorization_ref": "auth.prom-t0025",
        "target_environment": "database:postgresql:prom-t0025-v1",
        "schema_name": "prom_t0025_v1",
        "username_secret_ref": _secret("user", "CHEM_COMPUTE_TEST_POSTGRES_USER"),
        "password_secret_ref": _secret("password", "CHEM_COMPUTE_TEST_POSTGRES_PASSWORD"),
    }
    values.update(updates)
    return build_postgresql_metadata_store_profile(**values)


def _secret(name: str, env_var: str) -> SecretRef:
    return SecretRef(
        secret_id=f"secret.prom-t0025.postgresql.{name}",
        env_var=env_var,
        scope=SecretScope.STAGING,
    )
