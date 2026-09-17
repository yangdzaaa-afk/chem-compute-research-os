from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from chem_compute_core.contracts import SecretRef, SecretScope
from chem_compute_ops.qdrant_vector_index import _build_qdrant_client
from qdrant_client import QdrantClient, models

from chem_compute_core import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    VectorIndexDistance,
    VectorIndexRebuildRequest,
    VectorIndexRebuildStatus,
    VectorIndexRecord,
    VectorIndexRollbackRequest,
    VectorIndexRollbackStatus,
    build_qdrant_vector_index_profile,
    issue_authorization_ticket_from_decision,
)
from chem_compute_ops import QdrantVectorIndexAdapter

PROFILE_ID = "vector.qdrant.prom-t0027"
AUTHORIZATION_ID = "auth.prom-t0027-qdrant-20260718-v1"
TARGET_ENVIRONMENT = "local-qdrant-prom-t0027"
COLLECTION_ALIAS = "knowledge-prom-t0027"


def test_qdrant_rebuild_refuses_before_secret_or_client_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile(
        api_key_secret_ref=SecretRef(
            secret_id="secret.prom-t0027.qdrant.api-key",
            env_var="CHEM_COMPUTE_TEST_QDRANT_API_KEY",
            scope=SecretScope.STAGING,
        )
    )
    client_calls: list[str] = []

    def forbidden_client_factory(*_args: object, **_kwargs: object) -> None:
        client_calls.append("called")
        raise AssertionError("authorization refusal must happen before client creation")

    monkeypatch.setenv("CHEM_COMPUTE_TEST_QDRANT_API_KEY", "qdrant-secret-value")
    adapter = QdrantVectorIndexAdapter(
        profile,
        ticket=_ticket(allowed_actions=["vector_index.rollback"]),
        operator="codex.test",
        purpose="prove Qdrant rebuild refusal precedes secret and client access",
        client_factory=forbidden_client_factory,
    )

    receipt = adapter.rebuild(_rebuild_request(profile, version=1))

    assert receipt.status == VectorIndexRebuildStatus.DENIED
    assert "action_not_authorized" in receipt.blockers
    assert client_calls == []
    assert "qdrant-secret-value" not in receipt.model_dump_json()


def test_qdrant_rebuild_is_idempotent_snapshots_and_rolls_back_alias() -> None:
    profile = _profile()
    client = QdrantClient(":memory:")
    snapshot_calls: list[str] = []
    snapshots: dict[str, list[models.SnapshotDescription]] = {}

    def create_snapshot(collection_name: str, wait: bool = True) -> models.SnapshotDescription:
        assert wait is True
        snapshot_calls.append(collection_name)
        description = models.SnapshotDescription(
            name=f"{collection_name}-snapshot-001",
            creation_time="2026-07-18T06:00:00Z",
            size=4096,
            checksum="snapshot-checksum-001",
        )
        snapshots.setdefault(collection_name, []).append(description)
        return description

    client.create_snapshot = create_snapshot  # type: ignore[method-assign]
    client.list_snapshots = (  # type: ignore[method-assign]
        lambda collection_name: snapshots.get(collection_name, [])
    )
    adapter = QdrantVectorIndexAdapter(
        profile,
        ticket=_ticket(),
        operator="yangz / Codex",
        purpose="PROM-T0027 Qdrant rebuild and rollback validation",
        client_factory=lambda _profile, _api_key: client,
    )

    first_request = _rebuild_request(profile, version=1)
    first = adapter.rebuild(first_request)
    replay = adapter.rebuild(first_request)
    second = adapter.rebuild(_rebuild_request(profile, version=2))

    assert first.status == VectorIndexRebuildStatus.REBUILT
    assert first.snapshot is None
    assert first.previous_collection_name is None
    assert first.source_refs == (
        "metadata.knowledge.chunk.alpha.v1",
        "metadata.knowledge.chunk.beta.v1",
    )
    assert first.artifact_receipt_refs == (
        "artifact.sha256.alpha.v1",
        "artifact.sha256.beta.v1",
    )
    assert replay.status == VectorIndexRebuildStatus.UNCHANGED
    assert replay.idempotent_replay is True
    assert replay.active_collection_name == first.active_collection_name
    assert replay.rollback_plan is None
    assert second.status == VectorIndexRebuildStatus.REBUILT
    assert second.previous_collection_name == first.active_collection_name
    assert second.snapshot is not None
    assert second.snapshot.collection_name == first.active_collection_name
    assert second.snapshot.checksum == "snapshot-checksum-001"
    assert snapshot_calls == [first.active_collection_name]

    points = client.retrieve(
        collection_name=COLLECTION_ALIAS,
        ids=[
            _point_id(PROFILE_ID, "chunk.alpha"),
            _point_id(PROFILE_ID, "chunk.gamma"),
        ],
        with_payload=True,
        with_vectors=True,
    )
    assert len(points) == 2
    payloads = {point.payload["vector_id"]: point.payload for point in points}
    assert payloads["chunk.alpha"]["source_ref"] == "metadata.knowledge.chunk.alpha.v2"
    assert payloads["chunk.gamma"]["artifact_receipt_refs"] == [
        "artifact.sha256.gamma.v2"
    ]
    assert all(
        payload["authoritative_source_ref"] == "metadata-snapshot.prom-t0027.v2"
        for payload in payloads.values()
    )

    assert second.rollback_plan is not None
    rollback_adapter = QdrantVectorIndexAdapter(
        profile,
        ticket=_ticket(
            allowed_actions=["vector_index.rollback"],
            allowed_commands=[_rollback_command(second.active_collection_name or "")],
        ),
        operator="yangz / Codex",
        purpose="PROM-T0027 exact Qdrant alias rollback validation",
        client_factory=lambda _profile, _api_key: client,
    )
    rolled_back = rollback_adapter.rollback(
        VectorIndexRollbackRequest(
            profile=profile,
            plan=second.rollback_plan,
            authorization_ticket=None,
            operator="yangz / Codex",
            purpose="PROM-T0027 exact Qdrant alias rollback validation",
        )
    )

    assert rolled_back.status == VectorIndexRollbackStatus.ROLLED_BACK
    assert rolled_back.restored_collection_name == first.active_collection_name
    assert rolled_back.removed_collection_name == second.active_collection_name
    assert rolled_back.replacement_collection_deleted is True
    assert second.active_collection_name not in {
        collection.name for collection in client.get_collections().collections
    }
    aliases = {alias.alias_name: alias.collection_name for alias in client.get_aliases().aliases}
    assert aliases[COLLECTION_ALIAS] == first.active_collection_name


@pytest.mark.integration
def test_qdrant_vector_index_real_rebuild_snapshot_and_rollback() -> None:
    endpoint = os.getenv("CHEM_COMPUTE_TEST_QDRANT_ENDPOINT")
    collection_alias = os.getenv("CHEM_COMPUTE_TEST_QDRANT_COLLECTION")
    if not endpoint or not collection_alias:
        pytest.skip("isolated Qdrant acceptance profile is not configured")

    authorization_id = os.getenv(
        "CHEM_COMPUTE_TEST_QDRANT_AUTHORIZATION_ID", AUTHORIZATION_ID
    )
    target_environment = os.getenv(
        "CHEM_COMPUTE_TEST_QDRANT_TARGET_ENVIRONMENT", TARGET_ENVIRONMENT
    )
    profile = _profile(
        endpoint=endpoint,
        collection_alias=collection_alias,
        authorization_id=authorization_id,
        target_environment=target_environment,
    )
    adapter = QdrantVectorIndexAdapter(
        profile,
        ticket=_ticket(
            authorization_id=authorization_id,
            target_environment=target_environment,
        ),
        operator="yangz / Codex",
        purpose="PROM-T0027 isolated Qdrant rebuild acceptance",
        client_factory=_build_qdrant_client,
    )
    first = adapter.rebuild(_rebuild_request(profile, version=1))
    replay = adapter.rebuild(_rebuild_request(profile, version=1))
    second = adapter.rebuild(_rebuild_request(profile, version=2))

    assert first.status == VectorIndexRebuildStatus.REBUILT, first.model_dump_json()
    assert replay.status == VectorIndexRebuildStatus.UNCHANGED, replay.model_dump_json()
    assert replay.idempotent_replay is True
    assert second.status == VectorIndexRebuildStatus.REBUILT, second.model_dump_json()
    assert second.snapshot is not None
    assert second.snapshot_created is True
    assert second.rollback_plan is not None

    rollback_adapter = QdrantVectorIndexAdapter(
        profile,
        ticket=_ticket(
            allowed_actions=["vector_index.rollback"],
            allowed_commands=[_rollback_command(second.active_collection_name or "")],
            authorization_id=authorization_id,
            target_environment=target_environment,
        ),
        operator="yangz / Codex",
        purpose="PROM-T0027 isolated Qdrant rollback acceptance",
        client_factory=_build_qdrant_client,
    )
    rolled_back = rollback_adapter.rollback(
        VectorIndexRollbackRequest(
            profile=profile,
            plan=second.rollback_plan,
            authorization_ticket=None,
            operator="yangz / Codex",
            purpose="PROM-T0027 isolated Qdrant rollback acceptance",
        )
    )

    assert rolled_back.status == VectorIndexRollbackStatus.ROLLED_BACK, (
        rolled_back.model_dump_json()
    )
    assert rolled_back.replacement_collection_deleted is True
    client = _build_qdrant_client(profile, None)
    aliases = {alias.alias_name: alias.collection_name for alias in client.get_aliases().aliases}
    assert aliases[collection_alias] == first.active_collection_name
    assert client.count(collection_name=collection_alias, exact=True).count == 2
    snapshots = client.list_snapshots(first.active_collection_name or "")
    assert any(snapshot.name == second.snapshot.snapshot_name for snapshot in snapshots)
    client.close()

    result_path = os.getenv("CHEM_COMPUTE_PROM_T0027_RESULT_PATH")
    if result_path:
        receipts = [
            adapter.get_authorization_receipt(ref)
            for ref in adapter.authorization_receipt_refs()
        ] + [
            rollback_adapter.get_authorization_receipt(ref)
            for ref in rollback_adapter.authorization_receipt_refs()
        ]
        result = {
            "schema_version": "chem_compute_ops.qdrant_acceptance.v1",
            "status": "pass",
            "authorization_id": profile.authorization_ref,
            "profile_id": profile.profile_id,
            "target_environment": profile.target_environment,
            "collection_alias": collection_alias,
            "first_collection": first.active_collection_name,
            "replacement_collection": second.active_collection_name,
            "record_set_sha256": second.record_set_sha256,
            "authoritative_source_ref": second.authoritative_source_ref,
            "source_refs": list(second.source_refs),
            "artifact_receipt_refs": list(second.artifact_receipt_refs),
            "snapshot": second.snapshot.model_dump(mode="json"),
            "idempotent_replay": replay.idempotent_replay,
            "rollback_status": str(rolled_back.status),
            "replacement_collection_deleted": rolled_back.replacement_collection_deleted,
            "authorization_receipt_ids": [receipt.receipt_id for receipt in receipts],
            "credential_values_recorded": False,
            "shared_infrastructure_touched": False,
        }
        Path(result_path).write_text(
            json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )


def _profile(
    *,
    endpoint: str = "http://127.0.0.1:59027",
    collection_alias: str = COLLECTION_ALIAS,
    api_key_secret_ref: SecretRef | None = None,
    authorization_id: str = AUTHORIZATION_ID,
    target_environment: str = TARGET_ENVIRONMENT,
):
    return build_qdrant_vector_index_profile(
        profile_id=PROFILE_ID,
        index_uri=endpoint,
        collection_name=collection_alias,
        dimension=3,
        distance=VectorIndexDistance.COSINE,
        provider_id="embedding.fixture.prom-t0027",
        authorization_ref=authorization_id,
        target_environment=target_environment,
        api_key_secret_ref=api_key_secret_ref,
        verify_tls=False,
        max_vectors=16,
    )


def _rebuild_request(profile: Any, *, version: int) -> VectorIndexRebuildRequest:
    vector_ids = ("alpha", "beta") if version == 1 else ("alpha", "gamma")
    records = tuple(
        VectorIndexRecord(
            vector_id=f"chunk.{vector_id}",
            embedding=(0.1 * version, 0.2 + len(vector_id), 0.3),
            metadata={"postgresql_record_id": f"knowledge.chunk.{vector_id}.v{version}"},
            source_ref=f"metadata.knowledge.chunk.{vector_id}.v{version}",
            artifact_receipt_refs=(f"artifact.sha256.{vector_id}.v{version}",),
        )
        for vector_id in vector_ids
    )
    return VectorIndexRebuildRequest(
        profile=profile,
        records=records,
        authorization_ticket=None,
        operator="yangz / Codex",
        purpose=f"PROM-T0027 Qdrant rebuild v{version}",
        idempotency_key=f"prom-t0027.rebuild.v{version}",
        authoritative_source_ref=f"metadata-snapshot.prom-t0027.v{version}",
    )


def _ticket(
    *,
    allowed_actions: list[str] | None = None,
    allowed_commands: list[str] | None = None,
    authorization_id: str = AUTHORIZATION_ID,
    target_environment: str = TARGET_ENVIRONMENT,
):
    return issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id=authorization_id,
            approval_decision_ref="operator.yangz.production-first-validation.20260718",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=allowed_actions
            or ["vector_index.rebuild", "vector_index.rollback"],
            runner_profile_refs=[PROFILE_ID],
            allowed_commands=allowed_commands
            or [
                _rebuild_command(1),
                _rebuild_command(2),
            ],
            resource_limits={"vector_count": 16},
            target_environment=target_environment,
            stop_conditions=[
                "stop on profile, alias, source, snapshot, authorization, or rollback mismatch"
            ],
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )


def _rebuild_command(version: int) -> str:
    return f"vector_index.rebuild:{PROFILE_ID}:prom-t0027.rebuild.v{version}"


def _rollback_command(replacement_collection: str) -> str:
    return f"vector_index.rollback:{PROFILE_ID}:{replacement_collection}"


def _point_id(profile_id: str, vector_id: str) -> str:
    from uuid import NAMESPACE_URL, uuid5

    return str(uuid5(NAMESPACE_URL, f"{profile_id}:{vector_id}"))
