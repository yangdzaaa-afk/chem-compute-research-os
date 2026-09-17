from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class StorageBoundaryAuditStatus(StrEnum):
    IMPLEMENTED = "implemented"
    PARTIAL = "partial"
    MISSING = "missing"


@dataclass(frozen=True)
class StorageBoundaryAuditFinding:
    capability_id: str
    owner_package: str
    status: StorageBoundaryAuditStatus
    current_models: tuple[str, ...]
    implemented_boundaries: tuple[str, ...]
    missing_boundaries: tuple[str, ...] = ()
    side_effect_level: str = "P0"
    requires_authorization: bool = False
    next_task: str = ""
    source_anchors: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


STORAGE_PLACEMENT_ANCHOR = "03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md:5"
AUTHORIZATION_ANCHOR = "docs/14_REAL_COMPUTE_AUTHORIZATION.md"
EVENT_REPLAY_ANCHOR = "03_执行与数据/10_事件总线_队列主题_重放策略.md:14"


STORAGE_BOUNDARY_AUDIT: tuple[StorageBoundaryAuditFinding, ...] = (
    StorageBoundaryAuditFinding(
        capability_id="local_metadata_and_developer_storage",
        owner_package="chem_compute_core",
        status=StorageBoundaryAuditStatus.PARTIAL,
        current_models=(
            "lifecycle_events.LifecycleEventModel",
            "artifact_provenance.ArtifactReceiptModel",
        ),
        implemented_boundaries=(
            "P0 local metadata validation",
            "fixture and developer-local file boundaries",
        ),
        missing_boundaries=(
            "durable local metadata profile",
            "transaction boundary",
            "local rollback implementation",
        ),
        side_effect_level="P0-P1",
        requires_authorization=False,
        next_task="SYS-T0063",
        source_anchors=(STORAGE_PLACEMENT_ANCHOR, AUTHORIZATION_ANCHOR),
        notes=(
            "local_only=true",
            "Development files and fixture DTOs are not product metadata, object-store, "
            "or vector-index persistence.",
        ),
    ),
    StorageBoundaryAuditFinding(
        capability_id="storage_placement_contract",
        owner_package="chem_compute_core",
        status=StorageBoundaryAuditStatus.PARTIAL,
        current_models=(
            "lifecycle_events.StoragePlane",
            "lifecycle_events.StoragePlacementRequest",
            "lifecycle_events.StoragePlacementPlanModel",
        ),
        implemented_boundaries=(
            "postgresql_metadata",
            "s3_object_payload",
            "qdrant_vector_index",
            "rebuild authority excludes cache and UI planes",
        ),
        missing_boundaries=(
            "durable profile implementation",
            "profile configuration validation",
            "storage write gate wiring",
        ),
        side_effect_level="P0",
        requires_authorization=False,
        next_task="SYS-T0063",
        source_anchors=(STORAGE_PLACEMENT_ANCHOR, EVENT_REPLAY_ANCHOR),
        notes=(
            "Placement plans are no-write metadata and do not create database, object, "
            "or vector records.",
        ),
    ),
    StorageBoundaryAuditFinding(
        capability_id="metadata_database_profile",
        owner_package="chem_compute_core,chem_compute_ops",
        status=StorageBoundaryAuditStatus.PARTIAL,
        current_models=("lifecycle_events.StoragePlacementPlanModel",),
        implemented_boundaries=(
            "metadata-plane selection",
            "local_sqlite_profile",
            "local_metadata_transaction_boundary",
            "local_shared_infrastructure_block",
        ),
        missing_boundaries=(
            "PostgreSQL",
            "production metadata DSN profile",
            "production metadata secret handling",
        ),
        side_effect_level="P1-P2",
        requires_authorization=True,
        next_task="SYS-T0063",
        source_anchors=(STORAGE_PLACEMENT_ANCHOR, AUTHORIZATION_ANCHOR),
        notes=(
            "SYS-T0063 implements an authorized local SQLite profile for isolated "
            "migration and transaction tests only; shared PostgreSQL remains gated.",
        ),
    ),
    StorageBoundaryAuditFinding(
        capability_id="artifact_object_store",
        owner_package="chem_compute_core,chem_compute_ops",
        status=StorageBoundaryAuditStatus.PARTIAL,
        current_models=(
            "object_store.ArtifactStore",
            "object_store.RetainedArtifactStore",
            "contracts.ArtifactReceipt",
            "artifact_provenance.ContentAddressedArtifactReferenceModel",
            "object_store.ObjectStoreArtifactMetadata",
            "object_store.ObjectStoreReadReceipt",
            "object_store.ObjectStoreRollbackReceipt",
        ),
        implemented_boundaries=(
            "artifact receipt shape",
            "content-hash validation",
            "versioned artifact-store write/read port",
            "local object store profile",
            "local namespace policy",
            "local authorization-gated object write",
            "content-addressed local object path",
            "immutable content and metadata manifest",
            "read-time content and manifest hash verification",
            "typed missing-artifact and integrity errors",
            "credential-free S3/MinIO profile with SecretRef bindings",
            "authorization before S3 secret resolution and client creation",
            "versioned S3 object and manifest write/read",
            "request and readback SHA-256 verification",
            "GOVERNANCE retention readback",
            "unprivileged retained-version delete refusal",
            "authorized exact-version rollback",
            "sanitized authorization and storage receipts",
        ),
        missing_boundaries=(
            "shared production S3 profile with verified TLS, HA, and replication",
            "production backup and cross-store recovery",
            "durable provenance and evidence binding",
        ),
        side_effect_level="P1-P5",
        requires_authorization=True,
        next_task="PROM-T0028",
        source_anchors=(STORAGE_PLACEMENT_ANCHOR, AUTHORIZATION_ANCHOR),
        notes=(
            "PROM-T0026 adds an ops-owned S3 adapter for an isolated MinIO candidate "
            "profile with retention and exact rollback; shared production storage and "
            "capability promotion remain separately gated.",
        ),
    ),
    StorageBoundaryAuditFinding(
        capability_id="vector_index_persistence",
        owner_package="chem_compute_core,chem_compute_ops",
        status=StorageBoundaryAuditStatus.PARTIAL,
        current_models=(
            "lifecycle_events.StoragePlane.QDRANT",
            "lifecycle_events.StoragePlacementPlanModel",
            "chem_compute_knowledge.vector_index.VectorIndexProfile",
            "chem_compute_knowledge.vector_index.VectorIndexWriteReceipt",
        ),
        implemented_boundaries=(
            "Qdrant placement classification",
            "local JSONL vector index profile",
            "local vector write authorization gate",
            "local vector read boundary",
            "no-secret provider config check",
        ),
        missing_boundaries=(
            "production Qdrant adapter",
            "production vector provider registry",
            "rebuild from PostgreSQL and artifact receipts",
        ),
        side_effect_level="P1-P5",
        requires_authorization=True,
        next_task="SYS-T0065",
        source_anchors=(STORAGE_PLACEMENT_ANCHOR, AUTHORIZATION_ANCHOR),
        notes=(
            "SYS-T0065 implements a local JSONL vector-index boundary for "
            "authorized pytest/temp storage only; production Qdrant remains gated.",
        ),
    ),
    StorageBoundaryAuditFinding(
        capability_id="migration_and_rollback",
        owner_package="chem_compute_core,chem_compute_ops",
        status=StorageBoundaryAuditStatus.PARTIAL,
        current_models=(
            "contracts.SchemaVersionRegistration",
            "metadata_store.MetadataStoreMigrationPlan",
        ),
        implemented_boundaries=(
            "schema compatibility metadata",
            "local SQLite migration executor",
            "local SQLite rollback executor",
            "local migration execution evidence",
        ),
        missing_boundaries=(
            "production PostgreSQL migration executor",
            "production backfill plan",
            "shared infrastructure execution evidence",
        ),
        side_effect_level="P1-P2",
        requires_authorization=True,
        next_task="SYS-T0063",
        source_anchors=(STORAGE_PLACEMENT_ANCHOR, AUTHORIZATION_ANCHOR),
        notes=(
            "Local migration and rollback execution is authorized for pytest temp "
            "SQLite databases; production migrations remain separately gated.",
        ),
    ),
    StorageBoundaryAuditFinding(
        capability_id="event_replay_storage_authority",
        owner_package="chem_compute_core,chem_compute_ops",
        status=StorageBoundaryAuditStatus.IMPLEMENTED,
        current_models=(
            "lifecycle_events.LifecycleEventModel",
            "lifecycle_events.StoragePlacementPlanModel",
            "chem_compute_ops.event_replay.reduce_lifecycle_event_stream",
        ),
        implemented_boundaries=(
            "projection-rebuild-only replay",
            "authoritative refs supplied before projection refresh",
            "cache and UI stores are forbidden authority planes",
        ),
        side_effect_level="P0",
        requires_authorization=False,
        next_task="SYS-T0063",
        source_anchors=(STORAGE_PLACEMENT_ANCHOR, EVENT_REPLAY_ANCHOR),
        notes=(
            "replay_is_not_authority=true",
            "Replay plans do not publish queues or write product storage.",
        ),
    ),
)


def audit_storage_boundaries() -> tuple[StorageBoundaryAuditFinding, ...]:
    return STORAGE_BOUNDARY_AUDIT
