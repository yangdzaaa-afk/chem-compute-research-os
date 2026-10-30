from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import get_type_hints

import pytest
from chem_compute_core.contracts import ArtifactRole, SecretRef, SecretScope
from pydantic import ValidationError

from chem_compute_core import (
    ARTIFACT_STORE_CONTRACT_VERSION,
    ArtifactStore,
    AuthorizationTicketModel,
    ObjectStoreArtifactMetadata,
    ObjectStoreBackend,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
    ObjectStoreRetentionMode,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
    SideEffectLevel,
    build_local_object_store_profile,
    build_s3_object_store_profile,
    evaluate_object_store_write_admission,
)


def test_artifact_store_contract_is_versioned_round_trip_port() -> None:
    assert ARTIFACT_STORE_CONTRACT_VERSION == "chem_compute_core.artifact_store.v1"
    assert hasattr(ArtifactStore, "read")
    assert hasattr(ArtifactStore, "write")
    assert not hasattr(ArtifactStore, "register_file")
    assert get_type_hints(ArtifactStore.write) == {
        "request": ObjectStoreWriteRequest,
        "return": ObjectStoreWriteReceipt,
    }
    assert get_type_hints(ArtifactStore.read) == {
        "request": ObjectStoreReadRequest,
        "return": ObjectStoreReadReceipt,
    }


def test_artifact_store_manifest_schema_tracks_persisted_metadata_contract() -> None:
    schema_path = (
        Path(__file__).resolve().parents[3] / "schemas" / "artifact_store_manifest.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))

    assert schema["$id"] == ARTIFACT_STORE_CONTRACT_VERSION
    assert schema["properties"]["contract_version"]["const"] == (ARTIFACT_STORE_CONTRACT_VERSION)
    required_fields = set(ObjectStoreArtifactMetadata.model_fields) - {
        "object_version_id",
        "retention_mode",
        "retain_until",
    }
    assert set(schema["required"]) == required_fields
    assert set(schema["properties"]) == set(ObjectStoreArtifactMetadata.model_fields)
    assert schema["properties"]["content_sha256"]["pattern"] == "^[0-9a-f]{64}$"
    assert (
        schema["properties"]["authorization_receipt_ref"]["properties"]["ref_id"]["pattern"]
        == "^authorization\\.receipt\\.v1\\.[0-9a-f]{64}$"
    )
    assert schema["additionalProperties"] is False


def test_artifact_store_manifest_model_rejects_unknown_fields() -> None:
    payload = {
        "contract_version": ARTIFACT_STORE_CONTRACT_VERSION,
        "profile_id": "artifact.local.prom-t0005",
        "namespace_id": "mission-alpha",
        "object_key": "raw/gaussian.com",
        "object_uri": "file:///tmp/artifact",
        "content_sha256": "0" * 64,
        "byte_size": 1,
        "media_type": "chemical/x-gaussian-input",
        "role": ArtifactRole.RENDERED_INPUT,
        "producer_ref": "task_node.gaussian.render",
        "producing_run_id": "run.gaussian.alpha",
        "authorization_receipt_ref": {
            "ref_id": f"authorization.receipt.v1.{'1' * 64}",
            "ref_type": "authorization_receipt",
        },
        "idempotency_key": "mission-alpha:raw/gaussian.com",
        "unexpected": "must not be ignored",
    }

    with pytest.raises(ValidationError, match="unexpected"):
        ObjectStoreArtifactMetadata.model_validate(payload)


def test_local_object_store_admission_binds_hash_and_authorization_receipt(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    content = b"rendered gaussian input\n"
    request = _request(
        profile,
        content=content,
        authorization_ticket=_ticket(profile.profile_id, storage_bytes=1024),
    )

    admission = evaluate_object_store_write_admission(
        request,
        adapter_profile=profile,
    )

    assert admission.allowed is True
    assert admission.blockers == ()
    assert admission.content_sha256 == sha256(content).hexdigest()
    assert admission.authorization_gate.status == "pass"
    assert admission.authorization_receipt_ref.ref_type == "authorization_receipt"
    assert not (tmp_path / "objects").exists()


def test_local_object_store_admission_denies_namespace_and_missing_ticket(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path)
    request = _request(
        profile,
        content=b"not allowed",
        authorization_ticket=None,
        object_key="private/secret.out",
    )

    admission = evaluate_object_store_write_admission(
        request,
        adapter_profile=profile,
    )

    assert admission.allowed is False
    assert "object_key_prefix_not_allowed" in admission.blockers
    assert "missing_authorization_ticket" in admission.blockers
    assert admission.authorization_receipt_ref.ref_type == "authorization_receipt"
    assert not (tmp_path / "objects").exists()


def test_empty_object_request_retains_hash_and_current_authorization(tmp_path: Path) -> None:
    profile = _profile(tmp_path)
    request = _request(
        profile,
        content=b"",
        authorization_ticket=_ticket(profile.profile_id, storage_bytes=0),
    )
    admission = evaluate_object_store_write_admission(request, adapter_profile=profile)

    assert admission.allowed
    assert admission.content_sha256 == sha256(b"").hexdigest()
    assert admission.authorization_receipt.requested_resources == {"storage_bytes": 0}
    assert not (tmp_path / "objects").exists()


def test_empty_object_support_does_not_supply_missing_content(tmp_path: Path) -> None:
    request = _request(_profile(tmp_path), content=b"present", authorization_ticket=None)
    payload = request.model_dump()
    del payload["content"]

    with pytest.raises(ValidationError, match="content"):
        ObjectStoreWriteRequest.model_validate(payload)


def test_s3_object_store_profile_binds_loopback_endpoint_credentials_and_retention() -> None:
    profile = build_s3_object_store_profile(
        profile_id="artifact.s3.prom-t0026.v1",
        base_uri="s3://chem-compute-prom-t0026/artifacts",
        endpoint_url="http://127.0.0.1:59026",
        region_name="us-east-1",
        authorization_ref="auth.prom-t0026-minio-v1",
        target_environment="local-isolated-minio",
        access_key_secret_ref=SecretRef(
            secret_id="secret.prom-t0026.minio.access",
            env_var="CHEM_COMPUTE_TEST_S3_ACCESS_KEY",
            scope=SecretScope.STAGING,
        ),
        secret_key_secret_ref=SecretRef(
            secret_id="secret.prom-t0026.minio.secret",
            env_var="CHEM_COMPUTE_TEST_S3_SECRET_KEY",
            scope=SecretScope.STAGING,
        ),
        verify_tls=False,
    )

    assert profile.backend == ObjectStoreBackend.S3
    assert profile.local_only is False
    assert profile.shared_infrastructure_allowed is False
    assert profile.persistent_write_scope == "s3_namespace_only"
    assert profile.requested_side_effect_level == SideEffectLevel.P4
    assert profile.retention_mode == ObjectStoreRetentionMode.GOVERNANCE
    assert profile.object_lock_required is True
    assert profile.versioning_required is True
    serialized = profile.model_dump_json()
    assert "CHEM_COMPUTE_TEST_S3_ACCESS_KEY" in serialized
    assert "CHEM_COMPUTE_TEST_S3_SECRET_KEY" in serialized
    assert "minio-access-value" not in serialized
    assert "minio-secret-value" not in serialized


def test_s3_object_store_admission_requires_retention_and_authorization() -> None:
    profile = build_s3_object_store_profile(
        profile_id="artifact.s3.prom-t0026.v1",
        base_uri="s3://chem-compute-prom-t0026/artifacts",
        endpoint_url="http://127.0.0.1:59026",
        region_name="us-east-1",
        authorization_ref="auth.prom-t0026-minio-v1",
        target_environment="local-isolated-minio",
        access_key_secret_ref=SecretRef(
            secret_id="secret.prom-t0026.minio.access",
            env_var="CHEM_COMPUTE_TEST_S3_ACCESS_KEY",
            scope=SecretScope.STAGING,
        ),
        secret_key_secret_ref=SecretRef(
            secret_id="secret.prom-t0026.minio.secret",
            env_var="CHEM_COMPUTE_TEST_S3_SECRET_KEY",
            scope=SecretScope.STAGING,
        ),
        verify_tls=False,
    )
    request = _request(
        profile,
        content=b"retained object requires explicit authorization",
        authorization_ticket=None,
    )

    admission = evaluate_object_store_write_admission(
        request,
        adapter_profile=profile,
    )

    assert admission.allowed is False
    assert "s3_retention_until_required" in admission.blockers
    assert "missing_authorization_ticket" in admission.blockers


def _profile(tmp_path: Path) -> ObjectStoreProfile:
    return build_local_object_store_profile(
        profile_id="artifact.local.prom-t0005",
        base_path=str(tmp_path / "objects"),
        authorization_ref="auth.prom-t0005-local-artifact-store-20260713",
        max_storage_mb=1,
    )


def _request(
    profile: ObjectStoreProfile,
    *,
    content: bytes,
    authorization_ticket: AuthorizationTicketModel | None,
    object_key: str = "raw/gaussian.com",
) -> ObjectStoreWriteRequest:
    return ObjectStoreWriteRequest(
        profile=profile,
        namespace_policy=ObjectStoreNamespacePolicy(
            namespace_id="mission-alpha",
            allowed_prefixes=("raw/",),
            max_object_bytes=1024,
        ),
        object_key=object_key,
        content=content,
        media_type="chemical/x-gaussian-input",
        role=ArtifactRole.RENDERED_INPUT,
        producer_ref="task_node.gaussian.render",
        producing_run_id="run.gaussian.alpha",
        authorization_ticket=authorization_ticket,
        operator="yangz / Codex",
        purpose="PROM-T0005 local artifact-store validation",
        idempotency_key="mission-alpha:raw/gaussian.com",
    )


def _ticket(profile_id: str, *, storage_bytes: int) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0005.local-artifact-store",
        approval_decision_ref="approval.prom-t0005.local-artifact-store",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["object_store.write"],
        runner_profile_refs=[profile_id],
        resource_limits={"storage_bytes": storage_bytes},
        target_environment="local",
        stop_conditions=["declared local artifact-store roots only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
