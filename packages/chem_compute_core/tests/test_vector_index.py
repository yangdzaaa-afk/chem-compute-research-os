from __future__ import annotations

import pytest
from chem_compute_core.contracts import SecretRef, SecretScope
from chem_compute_core.vector_index import (
    VECTOR_INDEX_CONTRACT_VERSION,
    VectorIndexBackend,
    VectorIndexDistance,
    VectorIndexRebuildRequest,
    VectorIndexRecord,
    build_qdrant_vector_index_profile,
)
from pydantic import ValidationError

from chem_compute_core import SideEffectLevel


def test_qdrant_vector_profile_requires_explicit_distance_and_safe_endpoint() -> None:
    profile = build_qdrant_vector_index_profile(
        profile_id="vector.qdrant.prom-t0027",
        index_uri="http://127.0.0.1:59027",
        collection_name="knowledge-prom-t0027",
        dimension=3,
        distance=VectorIndexDistance.COSINE,
        provider_id="embedding.fixture.prom-t0027",
        authorization_ref="auth.prom-t0027-qdrant-20260718-v1",
        target_environment="local-qdrant-prom-t0027",
        verify_tls=False,
        max_vectors=16,
    )

    assert profile.contract_version == VECTOR_INDEX_CONTRACT_VERSION
    assert profile.backend == VectorIndexBackend.QDRANT
    assert profile.distance == VectorIndexDistance.COSINE
    assert profile.local_only is False
    assert profile.shared_infrastructure_allowed is False
    assert profile.persistent_write_scope == "qdrant_collection_alias_only"
    assert profile.requested_side_effect_level == SideEffectLevel.P4
    assert profile.api_key_secret_ref is None

    with pytest.raises(ValidationError, match="verified HTTPS"):
        build_qdrant_vector_index_profile(
            profile_id="vector.qdrant.shared",
            index_uri="http://qdrant.example.invalid:6333",
            collection_name="knowledge-shared",
            dimension=3,
            distance=VectorIndexDistance.COSINE,
            provider_id="embedding.shared",
            authorization_ref="auth.shared",
            target_environment="shared-qdrant",
            api_key_secret_ref=SecretRef(
                secret_id="secret.qdrant.shared",
                env_var="CHEM_COMPUTE_QDRANT_API_KEY",
                scope=SecretScope.PRODUCTION,
            ),
            shared_infrastructure_allowed=True,
            verify_tls=False,
        )


def test_vector_rebuild_request_binds_authoritative_evidence_sources() -> None:
    profile = build_qdrant_vector_index_profile(
        profile_id="vector.qdrant.prom-t0027",
        index_uri="http://localhost:59027",
        collection_name="knowledge-prom-t0027",
        dimension=3,
        distance=VectorIndexDistance.DOT,
        provider_id="embedding.fixture.prom-t0027",
        authorization_ref="auth.prom-t0027-qdrant-20260718-v1",
        target_environment="local-qdrant-prom-t0027",
        verify_tls=False,
    )
    record = VectorIndexRecord(
        vector_id="chunk.alpha",
        embedding=(0.1, 0.2, 0.3),
        metadata={"postgresql_record_id": "knowledge.chunk.alpha"},
        source_ref="metadata.knowledge.chunk.alpha",
        artifact_receipt_refs=("artifact.sha256.alpha",),
    )

    request = VectorIndexRebuildRequest(
        profile=profile,
        records=(record,),
        authorization_ticket=None,
        operator="codex.test",
        purpose="bind the exact rebuild source before authorization",
        idempotency_key="prom-t0027.rebuild.v1",
        authoritative_source_ref="metadata-snapshot.prom-t0027.v1",
    )

    assert request.records == (record,)
    assert request.authoritative_source_ref == "metadata-snapshot.prom-t0027.v1"
