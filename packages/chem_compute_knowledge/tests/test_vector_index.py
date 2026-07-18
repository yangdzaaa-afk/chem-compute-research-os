from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from chem_compute_core.contracts import SecretRef, SecretScope

from chem_compute_core import AuthorizationTicketModel, SideEffectLevel
from chem_compute_knowledge import (
    VectorIndexDistance,
    VectorIndexRecord,
    VectorIndexWriteRequest,
    VectorIndexWriteStatus,
    build_local_vector_index_profile,
    build_qdrant_vector_index_profile,
    read_local_vector_index_records,
    write_local_vector_index_records,
)


def test_local_vector_index_writes_and_reads_authorized_records(tmp_path: Path) -> None:
    profile = build_local_vector_index_profile(
        profile_id="vector.local.sys-t0065",
        index_path=str(tmp_path / "vectors.jsonl"),
        collection_name="knowledge-fixture",
        dimension=3,
        provider_id="vector-provider.local-jsonl",
        authorization_ref="auth.sys-t0065-local-vector-index-20260712",
    )

    receipt = write_local_vector_index_records(
        VectorIndexWriteRequest(
            profile=profile,
            records=(
                VectorIndexRecord(
                    vector_id="chunk.alpha",
                    embedding=(0.1, 0.2, 0.3),
                    metadata={"source": "dry-run"},
                    source_ref="artifact.sha256.alpha",
                    artifact_receipt_refs=("artifact.sha256.alpha",),
                ),
            ),
            authorization_ticket=_ticket(profile.profile_id),
            operator="yangz / Codex",
            purpose="SYS-T0065 local vector index validation",
            idempotency_key="vector.local.sys-t0065:chunk.alpha",
        )
    )

    assert receipt.status == VectorIndexWriteStatus.STORED
    assert receipt.record_ids == ("chunk.alpha",)
    assert receipt.shared_infrastructure_touched is False
    assert (tmp_path / "vectors.jsonl").exists()
    stored = read_local_vector_index_records(profile)
    assert [record.vector_id for record in stored] == ["chunk.alpha"]
    assert stored[0].embedding == (0.1, 0.2, 0.3)


def test_vector_index_write_requires_authorization_ticket(tmp_path: Path) -> None:
    profile = build_local_vector_index_profile(
        profile_id="vector.local.sys-t0065",
        index_path=str(tmp_path / "vectors.jsonl"),
        collection_name="knowledge-fixture",
        dimension=3,
        provider_id="vector-provider.local-jsonl",
        authorization_ref="auth.sys-t0065-local-vector-index-20260712",
    )

    receipt = write_local_vector_index_records(
        VectorIndexWriteRequest(
            profile=profile,
            records=(
                VectorIndexRecord(
                    vector_id="chunk.alpha",
                    embedding=(0.1, 0.2, 0.3),
                    metadata={"source": "dry-run"},
                    source_ref="artifact.sha256.alpha",
                ),
            ),
            authorization_ticket=None,
            operator="yangz / Codex",
            purpose="SYS-T0065 local vector index denial validation",
            idempotency_key="vector.local.sys-t0065:chunk.alpha",
        )
    )

    assert receipt.status == VectorIndexWriteStatus.DENIED
    assert "missing_authorization_ticket" in receipt.blockers
    assert not (tmp_path / "vectors.jsonl").exists()


def test_qdrant_vector_index_write_is_denied_without_adapter_or_local_profile() -> None:
    profile = build_qdrant_vector_index_profile(
        profile_id="vector.qdrant.sys-t0065",
        index_uri="https://qdrant.example.invalid:6333",
        collection_name="knowledge-prod",
        dimension=3,
        distance=VectorIndexDistance.COSINE,
        provider_id="vector-provider.qdrant",
        authorization_ref="auth.sys-t0065-local-vector-index-20260712",
        target_environment="shared-qdrant",
        api_key_secret_ref=SecretRef(
            secret_id="secret.qdrant.sys-t0065",
            env_var="CHEM_COMPUTE_QDRANT_API_KEY",
            scope=SecretScope.PRODUCTION,
        ),
        shared_infrastructure_allowed=True,
    )

    receipt = write_local_vector_index_records(
        VectorIndexWriteRequest(
            profile=profile,
            records=(
                VectorIndexRecord(
                    vector_id="chunk.alpha",
                    embedding=(0.1, 0.2, 0.3),
                    metadata={"source": "dry-run"},
                    source_ref="artifact.sha256.alpha",
                ),
            ),
            authorization_ticket=None,
            operator="yangz / Codex",
            purpose="SYS-T0065 shared vector index denial validation",
            idempotency_key="vector.qdrant.sys-t0065:chunk.alpha",
        )
    )

    assert receipt.status == VectorIndexWriteStatus.DENIED
    assert "missing_authorization_ticket" in receipt.blockers
    assert "qdrant_adapter_not_implemented" in receipt.blockers
    assert "shared_infrastructure_write_blocked" in receipt.blockers
    assert receipt.shared_infrastructure_touched is False


def test_vector_index_write_rejects_dimension_mismatch(tmp_path: Path) -> None:
    profile = build_local_vector_index_profile(
        profile_id="vector.local.sys-t0065",
        index_path=str(tmp_path / "vectors.jsonl"),
        collection_name="knowledge-fixture",
        dimension=3,
        provider_id="vector-provider.local-jsonl",
        authorization_ref="auth.sys-t0065-local-vector-index-20260712",
    )

    receipt = write_local_vector_index_records(
        VectorIndexWriteRequest(
            profile=profile,
            records=(
                VectorIndexRecord(
                    vector_id="chunk.bad",
                    embedding=(0.1, 0.2),
                    metadata={"source": "dry-run"},
                    source_ref="artifact.sha256.bad",
                ),
            ),
            authorization_ticket=_ticket(profile.profile_id),
            operator="yangz / Codex",
            purpose="SYS-T0065 local vector index validation",
            idempotency_key="vector.local.sys-t0065:chunk.bad",
        )
    )

    assert receipt.status == VectorIndexWriteStatus.DENIED
    assert "embedding_dimension_mismatch:chunk.bad" in receipt.blockers
    assert not (tmp_path / "vectors.jsonl").exists()


def _ticket(profile_id: str) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.sys-t0065.local-vector-index",
        approval_decision_ref="approval.sys-t0065.local-vector-index",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["vector_index.write"],
        runner_profile_refs=[profile_id],
        resource_limits={"vector_count": 10, "storage_bytes": 4096},
        target_environment="local",
        stop_conditions=["pytest temp vector writes only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
