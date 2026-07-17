from __future__ import annotations

import re
from enum import StrEnum
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.authorization import SideEffectLevel
from chem_compute_core.contracts import DomainRef, SecretRef
from chem_compute_core.lifecycle_events import StoragePlane

METADATA_STORE_PROFILE_CONTRACT_VERSION = "chem_compute_core.metadata_store_profile.v1"
_SAFE_POSTGRESQL_SCHEMA = re.compile(r"[a-z][a-z0-9_]{0,62}")


class MetadataStoreBackend(StrEnum):
    LOCAL_SQLITE = "local_sqlite"
    POSTGRESQL = "postgresql"


class MetadataStoreProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = METADATA_STORE_PROFILE_CONTRACT_VERSION
    profile_id: str = Field(min_length=1)
    backend: MetadataStoreBackend
    database_uri: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    target_environment: str = Field(default="local", min_length=1)
    storage_plane: StoragePlane = StoragePlane.POSTGRESQL
    local_only: bool = True
    shared_infrastructure_allowed: bool = False
    persistent_write_scope: str = "local_sqlite_only"
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P3
    max_storage_mb: float = Field(default=50.0, gt=0)
    schema_name: str = "main"
    username_secret_ref: SecretRef | None = None
    password_secret_ref: SecretRef | None = None
    ssl_mode: str = "disable"
    connect_timeout_seconds: int = Field(default=10, ge=1, le=60)
    statement_timeout_ms: int = Field(default=30000, ge=1000, le=86400000)

    @model_validator(mode="after")
    def validate_profile_boundary(self) -> MetadataStoreProfile:
        if self.contract_version != METADATA_STORE_PROFILE_CONTRACT_VERSION:
            raise ValueError("metadata store profile contract version mismatch")
        if self.storage_plane != StoragePlane.POSTGRESQL:
            raise ValueError("metadata store profiles must target the metadata plane")
        if self.backend == MetadataStoreBackend.LOCAL_SQLITE:
            if not self.database_uri.startswith("sqlite:///"):
                raise ValueError("local sqlite profiles require sqlite:/// database_uri")
            if self.shared_infrastructure_allowed:
                raise ValueError("local metadata profiles cannot allow shared infrastructure")
            if not self.local_only:
                raise ValueError("local sqlite profiles must be local_only")
            if self.persistent_write_scope != "local_sqlite_only":
                raise ValueError("local sqlite profiles must use local_sqlite_only write scope")
            if self.username_secret_ref is not None or self.password_secret_ref is not None:
                raise ValueError("local sqlite profiles cannot bind database credentials")
            if self.schema_name != "main":
                raise ValueError("local sqlite profiles must use the main schema")
        if self.backend == MetadataStoreBackend.POSTGRESQL:
            parsed = urlsplit(self.database_uri)
            if (
                parsed.scheme != "postgresql"
                or parsed.hostname is None
                or not parsed.path.strip("/")
            ):
                raise ValueError("postgresql metadata profiles require a database endpoint")
            if parsed.username is not None or parsed.password is not None:
                raise ValueError("postgresql database_uri must not embed credentials")
            if parsed.query or parsed.fragment:
                raise ValueError("postgresql database_uri must not contain query or fragment data")
            if self.local_only:
                raise ValueError("postgresql metadata profiles cannot be local_only")
            if _SAFE_POSTGRESQL_SCHEMA.fullmatch(self.schema_name) is None:
                raise ValueError("postgresql metadata profiles require a safe schema name")
            if self.username_secret_ref is None or self.password_secret_ref is None:
                raise ValueError(
                    "postgresql metadata profiles require username and password SecretRef values"
                )
            if self.username_secret_ref.env_var == self.password_secret_ref.env_var:
                raise ValueError(
                    "postgresql credential refs must use distinct environment variables"
                )
            if self.persistent_write_scope != "postgresql_schema_only":
                raise ValueError("postgresql profiles must use postgresql_schema_only write scope")
            if self.requested_side_effect_level not in {
                SideEffectLevel.P4,
                SideEffectLevel.P5,
                SideEffectLevel.P6,
            }:
                raise ValueError("postgresql profiles require a P4+ side-effect level")
            if self.shared_infrastructure_allowed:
                if self.ssl_mode != "verify-full":
                    raise ValueError("shared PostgreSQL profiles require ssl_mode verify-full")
            elif parsed.hostname not in {"127.0.0.1", "::1", "localhost"}:
                raise ValueError("isolated PostgreSQL profiles must use a loopback endpoint")
        return self


class MetadataStoreMigration(BaseModel):
    model_config = ConfigDict(frozen=True)

    migration_id: str = Field(min_length=1)
    target_version: int = Field(gt=0)
    apply_sql: tuple[str, ...] = Field(min_length=1)
    rollback_sql: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_sql(self) -> MetadataStoreMigration:
        if any(not statement.strip() for statement in self.apply_sql):
            raise ValueError("apply_sql statements must not be blank")
        if any(not statement.strip() for statement in self.rollback_sql):
            raise ValueError("rollback_sql statements must not be blank")
        return self


class MetadataStoreMigrationPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile: MetadataStoreProfile
    migrations: tuple[MetadataStoreMigration, ...] = Field(min_length=1)
    target_version: int = 0
    rollback_supported: bool = False
    shared_infrastructure_touched: bool = False
    replay_is_authority: bool = False

    @model_validator(mode="after")
    def validate_plan(self) -> MetadataStoreMigrationPlan:
        versions = [migration.target_version for migration in self.migrations]
        if len(versions) != len(set(versions)):
            raise ValueError("metadata migrations must have unique target versions")
        if versions != sorted(versions):
            raise ValueError("metadata migrations must be sorted by target_version")
        if self.profile.backend == MetadataStoreBackend.POSTGRESQL and any(
            "{schema}" not in statement
            for migration in self.migrations
            for statement in (*migration.apply_sql, *migration.rollback_sql)
        ):
            raise ValueError("postgresql migration SQL requires the {schema} placeholder")
        object.__setattr__(self, "target_version", max(versions))
        object.__setattr__(self, "rollback_supported", True)
        object.__setattr__(
            self,
            "shared_infrastructure_touched",
            self.profile.shared_infrastructure_allowed,
        )
        return self


class MetadataStoreRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    record_id: str = Field(min_length=1)
    record_type: str = Field(min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)
    authoritative_refs: tuple[str, ...] = Field(min_length=1)
    artifact_receipt_refs: tuple[str, ...] = ()
    idempotency_key: str = Field(min_length=1)


class MetadataStoreTransactionRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    transaction_id: str = Field(min_length=1)
    profile: MetadataStoreProfile
    records: tuple[MetadataStoreRecord, ...] = Field(min_length=1)
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P3

    @model_validator(mode="after")
    def validate_transaction_boundary(self) -> MetadataStoreTransactionRequest:
        if (
            self.profile.backend == MetadataStoreBackend.LOCAL_SQLITE
            and self.profile.shared_infrastructure_allowed
        ):
            raise ValueError("metadata transaction cannot touch shared infrastructure")
        if (
            self.profile.backend == MetadataStoreBackend.POSTGRESQL
            and self.requested_side_effect_level
            not in {SideEffectLevel.P4, SideEffectLevel.P5, SideEffectLevel.P6}
        ):
            raise ValueError("postgresql metadata transactions require P4+ admission")
        record_ids = [record.record_id for record in self.records]
        if len(record_ids) != len(set(record_ids)):
            raise ValueError("metadata transaction records must be unique")
        return self


class MetadataStoreMigrationRunReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile_id: str = Field(min_length=1)
    database_uri: str = Field(min_length=1)
    status: str = Field(min_length=1)
    applied_versions: tuple[int, ...] = ()
    failed_migration_id: str | None = None
    failure_class: str | None = None
    shared_infrastructure_touched: bool = False
    persistent_write_scope: str = "local_sqlite_only"
    schema_name: str = "main"
    target_environment: str = "local"
    authorization_receipt_ref: DomainRef | None = None
    connection_attempted: bool = False
    database_write_performed: bool = False
    idempotent_replay: bool = False
    migration_history_sha256: str | None = None


class MetadataStoreRollbackReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile_id: str = Field(min_length=1)
    database_uri: str = Field(min_length=1)
    status: str = Field(min_length=1)
    rolled_back_versions: tuple[int, ...] = ()
    failed_migration_id: str | None = None
    failure_class: str | None = None
    shared_infrastructure_touched: bool = False
    persistent_write_scope: str = "local_sqlite_only"
    schema_name: str = "main"
    target_environment: str = "local"
    authorization_receipt_ref: DomainRef | None = None
    connection_attempted: bool = False
    database_write_performed: bool = False
    migration_history_sha256: str | None = None


class MetadataStoreTransactionReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    transaction_id: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    status: str = Field(min_length=1)
    record_ids: tuple[str, ...] = ()
    failure_class: str | None = None
    shared_infrastructure_touched: bool = False
    persistent_write_scope: str = "local_sqlite_only"
    database_uri: str = ""
    schema_name: str = "main"
    target_environment: str = "local"
    authorization_receipt_ref: DomainRef | None = None
    connection_attempted: bool = False
    database_write_performed: bool = False


def build_local_metadata_store_profile(
    *,
    profile_id: str,
    database_path: str,
    authorization_ref: str,
    max_storage_mb: float = 50.0,
) -> MetadataStoreProfile:
    return MetadataStoreProfile(
        profile_id=profile_id,
        backend=MetadataStoreBackend.LOCAL_SQLITE,
        database_uri=f"sqlite:///{database_path}",
        authorization_ref=authorization_ref,
        max_storage_mb=max_storage_mb,
    )


def build_postgresql_metadata_store_profile(
    *,
    profile_id: str,
    database_uri: str,
    authorization_ref: str,
    target_environment: str,
    schema_name: str,
    username_secret_ref: SecretRef,
    password_secret_ref: SecretRef,
    shared_infrastructure_allowed: bool = False,
    ssl_mode: str = "disable",
    connect_timeout_seconds: int = 10,
    statement_timeout_ms: int = 30000,
    max_storage_mb: float = 16.0,
) -> MetadataStoreProfile:
    return MetadataStoreProfile(
        profile_id=profile_id,
        backend=MetadataStoreBackend.POSTGRESQL,
        database_uri=database_uri,
        authorization_ref=authorization_ref,
        target_environment=target_environment,
        local_only=False,
        shared_infrastructure_allowed=shared_infrastructure_allowed,
        persistent_write_scope="postgresql_schema_only",
        requested_side_effect_level=SideEffectLevel.P4,
        max_storage_mb=max_storage_mb,
        schema_name=schema_name,
        username_secret_ref=username_secret_ref,
        password_secret_ref=password_secret_ref,
        ssl_mode=ssl_mode,
        connect_timeout_seconds=connect_timeout_seconds,
        statement_timeout_ms=statement_timeout_ms,
    )
