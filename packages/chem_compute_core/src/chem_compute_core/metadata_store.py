from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.authorization import SideEffectLevel
from chem_compute_core.lifecycle_events import StoragePlane


class MetadataStoreBackend(StrEnum):
    LOCAL_SQLITE = "local_sqlite"
    POSTGRESQL = "postgresql"


class MetadataStoreProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile_id: str = Field(min_length=1)
    backend: MetadataStoreBackend
    database_uri: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    storage_plane: StoragePlane = StoragePlane.POSTGRESQL
    local_only: bool = True
    shared_infrastructure_allowed: bool = False
    persistent_write_scope: str = "local_sqlite_only"
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P3
    max_storage_mb: float = Field(default=50.0, gt=0)

    @model_validator(mode="after")
    def validate_profile_boundary(self) -> MetadataStoreProfile:
        if self.storage_plane != StoragePlane.POSTGRESQL:
            raise ValueError("metadata store profiles must target the metadata plane")
        if self.backend == MetadataStoreBackend.LOCAL_SQLITE:
            if not self.database_uri.startswith("sqlite:///"):
                raise ValueError("local sqlite profiles require sqlite:/// database_uri")
            if self.shared_infrastructure_allowed:
                raise ValueError(
                    "local metadata profiles cannot allow shared infrastructure"
                )
            if not self.local_only:
                raise ValueError("local sqlite profiles must be local_only")
            if self.persistent_write_scope != "local_sqlite_only":
                raise ValueError(
                    "local sqlite profiles must use local_sqlite_only write scope"
                )
        if self.backend == MetadataStoreBackend.POSTGRESQL and self.local_only:
            raise ValueError("postgresql metadata profiles cannot be local_only")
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
        if self.profile.backend != MetadataStoreBackend.LOCAL_SQLITE:
            raise ValueError("SYS-T0063 migration plan supports local sqlite only")
        versions = [migration.target_version for migration in self.migrations]
        if len(versions) != len(set(versions)):
            raise ValueError("metadata migrations must have unique target versions")
        if versions != sorted(versions):
            raise ValueError("metadata migrations must be sorted by target_version")
        object.__setattr__(self, "target_version", max(versions))
        object.__setattr__(self, "rollback_supported", True)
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
        if self.profile.backend != MetadataStoreBackend.LOCAL_SQLITE:
            raise ValueError("metadata transaction tests support local sqlite only")
        if self.profile.shared_infrastructure_allowed:
            raise ValueError("metadata transaction cannot touch shared infrastructure")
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


class MetadataStoreTransactionReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    transaction_id: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    status: str = Field(min_length=1)
    record_ids: tuple[str, ...] = ()
    failure_class: str | None = None
    shared_infrastructure_touched: bool = False
    persistent_write_scope: str = "local_sqlite_only"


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
