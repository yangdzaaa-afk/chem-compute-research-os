import importlib
import importlib.util

import chem_compute_core as core


def test_storage_boundary_audit_separates_local_only_and_authorized_actions() -> None:
    spec = importlib.util.find_spec("chem_compute_core._storage_boundary_audit")
    assert spec is not None, "storage boundary audit module must exist"

    audit_module = importlib.import_module("chem_compute_core._storage_boundary_audit")
    findings = {
        finding.capability_id: finding
        for finding in audit_module.audit_storage_boundaries()
    }

    assert set(findings) == {
        "local_metadata_and_developer_storage",
        "storage_placement_contract",
        "metadata_database_profile",
        "artifact_object_store",
        "vector_index_persistence",
        "migration_and_rollback",
        "event_replay_storage_authority",
    }

    local = findings["local_metadata_and_developer_storage"]
    assert local.status == audit_module.StorageBoundaryAuditStatus.PARTIAL
    assert local.requires_authorization is False
    assert "local_only=true" in local.notes

    placement = findings["storage_placement_contract"]
    assert placement.owner_package == "chem_compute_core"
    assert placement.status == audit_module.StorageBoundaryAuditStatus.PARTIAL
    assert {"postgresql_metadata", "s3_object_payload", "qdrant_vector_index"}.issubset(
        placement.implemented_boundaries
    )
    assert "durable profile implementation" in placement.missing_boundaries

    metadata = findings["metadata_database_profile"]
    assert metadata.status == audit_module.StorageBoundaryAuditStatus.PARTIAL
    assert metadata.requires_authorization is True
    assert "local_sqlite_profile" in metadata.implemented_boundaries
    assert "PostgreSQL" in metadata.missing_boundaries

    object_store = findings["artifact_object_store"]
    assert object_store.status == audit_module.StorageBoundaryAuditStatus.PARTIAL
    assert object_store.requires_authorization is True
    assert "local authorization-gated object write" in object_store.implemented_boundaries
    assert "versioned artifact-store write/read port" in object_store.implemented_boundaries
    assert "read-time content and manifest hash verification" in (
        object_store.implemented_boundaries
    )
    assert "versioned S3 object and manifest write/read" in (
        object_store.implemented_boundaries
    )
    assert "GOVERNANCE retention readback" in object_store.implemented_boundaries
    assert "authorized exact-version rollback" in object_store.implemented_boundaries
    assert "shared production S3 profile with verified TLS, HA, and replication" in (
        object_store.missing_boundaries
    )
    assert object_store.next_task == "PROM-T0028"

    vector = findings["vector_index_persistence"]
    assert vector.status == audit_module.StorageBoundaryAuditStatus.PARTIAL
    assert vector.requires_authorization is True
    assert "local JSONL vector index profile" in vector.implemented_boundaries
    assert "production Qdrant adapter" in vector.missing_boundaries

    migration = findings["migration_and_rollback"]
    assert migration.status == audit_module.StorageBoundaryAuditStatus.PARTIAL
    assert migration.requires_authorization is True
    assert migration.next_task == "SYS-T0063"
    assert "local SQLite migration executor" in migration.implemented_boundaries

    replay = findings["event_replay_storage_authority"]
    assert replay.status == audit_module.StorageBoundaryAuditStatus.IMPLEMENTED
    assert replay.requires_authorization is False
    assert "replay_is_not_authority=true" in replay.notes

    for finding in findings.values():
        assert finding.source_anchors

    assert "audit_storage_boundaries" not in core.__all__
    assert not hasattr(core, "audit_storage_boundaries")
