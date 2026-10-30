from __future__ import annotations

import base64
import json
import os
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from botocore.exceptions import ClientError  # type: ignore[import-untyped]
from chem_compute_core.contracts import ArtifactRole, SecretRef, SecretScope
from chem_compute_ops.s3_artifact_store import _build_boto3_s3_client

from chem_compute_core import (
    AuthorizationTicketIssueRequest,
    AuthorizationTicketModel,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreReadRequest,
    ObjectStoreRollbackRequest,
    ObjectStoreRollbackStatus,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    SideEffectLevel,
    build_s3_object_store_profile,
    issue_authorization_ticket_from_decision,
)
from chem_compute_ops import S3ArtifactStoreAdapter

PROFILE_ID = os.getenv("CHEM_COMPUTE_TEST_S3_PROFILE_ID", "artifact.s3.prom-t0026.v1")
AUTHORIZATION_ID = os.getenv(
    "CHEM_COMPUTE_TEST_S3_AUTHORIZATION_ID",
    "auth.prom-t0026-minio-v1-20260718",
)
TARGET_ENVIRONMENT = os.getenv(
    "CHEM_COMPUTE_TEST_S3_TARGET_ENVIRONMENT",
    "object-store:minio:prom-t0026-v1",
)
NAMESPACE_ID = os.getenv("CHEM_COMPUTE_TEST_S3_NAMESPACE_ID", "prom-t0026-v1")
OBJECT_KEY = "raw/prom-t0026.txt"
CONTENT = b"Chem Compute PROM-T0026 retained artifact\n"
CONTENT_SHA256 = sha256(CONTENT).hexdigest()
RETAIN_UNTIL = datetime(2035, 1, 1, tzinfo=UTC)


def test_s3_artifact_store_refuses_unauthorized_write_before_client_or_secret_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    ticket = _ticket(
        allowed_actions=["object_store.read"],
        allowed_commands=[_read_command()],
    )
    client_calls: list[str] = []

    def forbidden_client_factory(*_args: object, **_kwargs: object) -> None:
        client_calls.append("called")
        raise AssertionError("authorization refusal must happen before client creation")

    monkeypatch.setenv("CHEM_COMPUTE_TEST_S3_ACCESS_KEY", "minio-access-value")
    monkeypatch.setenv("CHEM_COMPUTE_TEST_S3_SECRET_KEY", "minio-secret-value")
    adapter = S3ArtifactStoreAdapter(
        profile,
        ticket=ticket,
        operator="codex.test",
        purpose="prove S3 writes refuse before client creation",
        client_factory=forbidden_client_factory,
    )

    receipt = adapter.write(_write_request(profile, ticket))

    assert receipt.status == ObjectStoreWriteStatus.DENIED
    assert "action_not_authorized" in receipt.blockers
    assert client_calls == []
    serialized = receipt.model_dump_json()
    assert "minio-access-value" not in serialized
    assert "minio-secret-value" not in serialized


def test_s3_artifact_store_writes_reads_refuses_delete_and_rolls_back_exact_versions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    ticket = _ticket()
    client = _InMemoryS3Client()
    factory_calls: list[dict[str, str | None]] = []

    def client_factory(
        _profile_value: object,
        access_key: str,
        secret_key: str,
        session_token: str | None,
    ) -> _InMemoryS3Client:
        factory_calls.append(
            {
                "access_key": access_key,
                "secret_key": secret_key,
                "session_token": session_token,
            }
        )
        return client

    monkeypatch.setenv("CHEM_COMPUTE_TEST_S3_ACCESS_KEY", "minio-access-value")
    monkeypatch.setenv("CHEM_COMPUTE_TEST_S3_SECRET_KEY", "minio-secret-value")
    adapter = S3ArtifactStoreAdapter(
        profile,
        ticket=ticket,
        operator="yangz / Codex",
        purpose="PROM-T0026 S3 retention and rollback validation",
        client_factory=client_factory,
    )

    write = adapter.write(_write_request(profile, ticket))

    assert write.status == ObjectStoreWriteStatus.STORED
    assert write.content_sha256 == CONTENT_SHA256
    assert write.object_version_id is not None
    assert write.manifest_version_id is not None
    assert write.retention_verified is True
    assert write.retain_until == RETAIN_UNTIL

    read = adapter.read(
        _read_request(
            profile,
            manifest_sha256=write.manifest_sha256 or "",
            object_version_id=write.object_version_id,
            manifest_version_id=write.manifest_version_id,
        )
    )

    assert read.content == CONTENT
    assert read.integrity_verified is True
    assert read.retention_verified is True
    assert read.object_version_id == write.object_version_id
    assert read.manifest_version_id == write.manifest_version_id
    rollback_request = ObjectStoreRollbackRequest(
        profile=profile,
        namespace_policy=_namespace_policy(),
        object_key=OBJECT_KEY,
        expected_sha256=CONTENT_SHA256,
        expected_manifest_sha256=write.manifest_sha256 or "",
        object_version_id=write.object_version_id or "",
        manifest_version_id=write.manifest_version_id or "",
        bypass_governance_retention=False,
    )
    refused = adapter.rollback(rollback_request)

    assert refused.status == ObjectStoreRollbackStatus.DENIED
    assert refused.rollback_performed is False
    assert "governance_bypass_required" in refused.blockers
    assert client.delete_calls == []

    rolled_back = adapter.rollback(
        rollback_request.model_copy(update={"bypass_governance_retention": True})
    )

    assert rolled_back.status == ObjectStoreRollbackStatus.ROLLED_BACK
    assert rolled_back.rollback_performed is True
    assert rolled_back.deleted_version_ids == (
        write.manifest_version_id,
        write.object_version_id,
    )
    assert len(client.delete_calls) == 2
    assert all(call["BypassGovernanceRetention"] is True for call in client.delete_calls)
    assert client.versions == {}
    assert factory_calls

    receipts = [
        adapter.get_authorization_receipt(ref) for ref in adapter.authorization_receipt_refs()
    ]
    serialized = "".join(
        [
            write.model_dump_json(),
            read.model_dump_json(),
            refused.model_dump_json(),
            rolled_back.model_dump_json(),
            *(receipt.model_dump_json() for receipt in receipts),
        ]
    )
    assert "minio-access-value" not in serialized
    assert "minio-secret-value" not in serialized


def test_s3_artifact_store_uses_explicit_secret_resolver_without_environment_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _profile()
    ticket = _ticket()
    client = _InMemoryS3Client()
    factory_calls: list[tuple[str, str, str | None]] = []
    resolved = {
        profile.access_key_secret_ref.secret_id: "protected-access-value",
        profile.secret_key_secret_ref.secret_id: "protected-secret-value",
    }

    monkeypatch.setenv("CHEM_COMPUTE_TEST_S3_ACCESS_KEY", "forbidden-env-access")
    monkeypatch.setenv("CHEM_COMPUTE_TEST_S3_SECRET_KEY", "forbidden-env-secret")

    def secret_resolver(ref: SecretRef) -> str | None:
        return resolved.get(ref.secret_id)

    def client_factory(
        _profile_value: object,
        access_key: str,
        secret_key: str,
        session_token: str | None,
    ) -> _InMemoryS3Client:
        factory_calls.append((access_key, secret_key, session_token))
        return client

    adapter = S3ArtifactStoreAdapter(
        profile,
        ticket=ticket,
        operator="yangz / Codex",
        purpose="TASK-0206 protected service credential resolution",
        client_factory=client_factory,
        secret_resolver=secret_resolver,
    )

    write = adapter.write(_write_request(profile, ticket))

    assert write.status == ObjectStoreWriteStatus.STORED
    assert factory_calls == [("protected-access-value", "protected-secret-value", None)]


@pytest.mark.integration
def test_s3_artifact_store_real_minio_retention_and_rollback() -> None:
    endpoint_url = os.getenv("CHEM_COMPUTE_TEST_S3_ENDPOINT")
    bucket = os.getenv("CHEM_COMPUTE_TEST_S3_BUCKET")
    if not endpoint_url or not bucket:
        pytest.skip("isolated MinIO acceptance profile is not configured")
    assert endpoint_url is not None
    assert bucket is not None

    profile = _profile(endpoint_url=endpoint_url, bucket=bucket)
    ticket = _ticket()
    clients: list[Any] = []

    def client_factory(
        profile_value: ObjectStoreProfile,
        access_key: str,
        secret_key: str,
        session_token: str | None,
    ) -> Any:
        client = _build_boto3_s3_client(
            profile_value,
            access_key,
            secret_key,
            session_token,
        )
        clients.append(client)
        return client

    adapter = S3ArtifactStoreAdapter(
        profile,
        ticket=ticket,
        operator="yangz / Codex",
        purpose="PROM-T0026 isolated MinIO retention and rollback acceptance",
        client_factory=client_factory,
    )
    write = adapter.write(_write_request(profile, ticket, retain_until=RETAIN_UNTIL))
    read = adapter.read(
        _read_request(
            profile,
            manifest_sha256=write.manifest_sha256 or "",
            object_version_id=write.object_version_id or "",
            manifest_version_id=write.manifest_version_id or "",
        )
    )
    rollback_request = ObjectStoreRollbackRequest(
        profile=profile,
        namespace_policy=_namespace_policy(),
        object_key=OBJECT_KEY,
        expected_sha256=CONTENT_SHA256,
        expected_manifest_sha256=write.manifest_sha256 or "",
        object_version_id=write.object_version_id or "",
        manifest_version_id=write.manifest_version_id or "",
        bypass_governance_retention=False,
    )
    refused = adapter.rollback(rollback_request)

    assert clients
    object_key = write.object_uri.split(f"s3://{bucket}/", maxsplit=1)[1].split(
        "?versionId=", maxsplit=1
    )[0]
    with pytest.raises(ClientError) as retained_delete:
        clients[-1].delete_object(
            Bucket=bucket,
            Key=object_key,
            VersionId=write.object_version_id,
        )
    retained_delete_error = retained_delete.value.response["Error"]["Code"]
    assert retained_delete_error in {"AccessDenied", "InvalidRequest"}

    rolled_back = adapter.rollback(
        rollback_request.model_copy(update={"bypass_governance_retention": True})
    )

    assert write.status == ObjectStoreWriteStatus.STORED
    assert write.retention_verified is True
    assert read.content == CONTENT
    assert read.integrity_verified is True
    assert read.retention_verified is True
    assert refused.status == ObjectStoreRollbackStatus.DENIED
    assert refused.rollback_performed is False
    assert rolled_back.status == ObjectStoreRollbackStatus.ROLLED_BACK
    assert rolled_back.rollback_performed is True

    access_key = os.environ["CHEM_COMPUTE_TEST_S3_ACCESS_KEY"]
    secret_key = os.environ["CHEM_COMPUTE_TEST_S3_SECRET_KEY"]
    receipts = [
        adapter.get_authorization_receipt(ref) for ref in adapter.authorization_receipt_refs()
    ]
    serialized = "".join(
        [
            write.model_dump_json(),
            read.model_dump_json(),
            refused.model_dump_json(),
            rolled_back.model_dump_json(),
            *(receipt.model_dump_json() for receipt in receipts),
        ]
    )
    assert access_key not in serialized
    assert secret_key not in serialized

    result_path = os.getenv("CHEM_COMPUTE_PROM_T0026_RESULT_PATH")
    if result_path:
        result = {
            "schema_version": "chem_compute_ops.s3_minio_acceptance.v1",
            "status": "pass",
            "authorization_id": AUTHORIZATION_ID,
            "profile_id": PROFILE_ID,
            "target_environment": TARGET_ENVIRONMENT,
            "namespace_id": NAMESPACE_ID,
            "bucket": bucket,
            "object_key": OBJECT_KEY,
            "object_uri": write.object_uri,
            "manifest_uri": write.manifest_uri,
            "content_sha256": write.content_sha256,
            "manifest_sha256": write.manifest_sha256,
            "object_version_id": write.object_version_id,
            "manifest_version_id": write.manifest_version_id,
            "retention_mode": str(write.retention_mode),
            "retain_until": (write.retain_until.isoformat() if write.retain_until else None),
            "retention_verified": write.retention_verified,
            "read_integrity_verified": read.integrity_verified,
            "server_delete_without_bypass_error": retained_delete_error,
            "adapter_refused_without_bypass": refused.status == ObjectStoreRollbackStatus.DENIED,
            "adapter_refusal_blockers": list(refused.blockers),
            "exact_version_rollback_status": str(rolled_back.status),
            "rollback_performed": rolled_back.rollback_performed,
            "deleted_version_ids": list(rolled_back.deleted_version_ids),
            "authorization_receipt_ids": [receipt.receipt_id for receipt in receipts],
            "credential_values_recorded": False,
            "shared_infrastructure_touched": False,
        }
        Path(result_path).write_text(
            json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )


def test_empty_s3_artifact_preserves_original_body_and_retained_versions() -> None:
    profile = _profile()
    digest = sha256(b"").hexdigest()
    write_command = f"object.write:{PROFILE_ID}:{NAMESPACE_ID}:{digest}"
    read_command = f"object.read:{PROFILE_ID}:{NAMESPACE_ID}:{digest}"
    ticket = _ticket(allowed_commands=[write_command, read_command])
    client = _InMemoryS3Client()
    adapter = S3ArtifactStoreAdapter(
        profile,
        ticket=ticket,
        operator="yangz / Codex",
        purpose="empty retained artifact engineering fixture",
        client_factory=lambda *_args: client,
        secret_resolver=lambda _ref: "fixture-only",
    )
    payload = _write_request(profile, ticket).model_dump()
    payload.update(content=b"", authorization_command=write_command)
    request = ObjectStoreWriteRequest.model_validate(payload)
    stored = adapter.write(request)

    assert stored.status == ObjectStoreWriteStatus.STORED
    assert stored.byte_size == 0
    assert stored.content_sha256 == digest
    assert stored.artifact_receipt.byte_size == 0
    assert stored.retention_verified
    assert stored.object_version_id and stored.manifest_version_id
    loaded = adapter.read(
        ObjectStoreReadRequest(
            profile=profile,
            namespace_policy=_namespace_policy(),
            object_key=request.object_key,
            expected_sha256=digest,
            expected_manifest_sha256=stored.manifest_sha256,
            object_version_id=stored.object_version_id,
            manifest_version_id=stored.manifest_version_id,
        )
    )
    assert loaded.content == b""
    assert loaded.integrity_verified and loaded.retention_verified
    assert loaded.object_version_id == stored.object_version_id
    assert loaded.manifest_version_id == stored.manifest_version_id
    assert loaded.artifact_receipt == stored.artifact_receipt
    assert client.delete_calls == []


def _profile(
    *,
    endpoint_url: str = "http://127.0.0.1:59026",
    bucket: str = "chem-compute-prom-t0026",
) -> ObjectStoreProfile:
    return build_s3_object_store_profile(
        profile_id=PROFILE_ID,
        base_uri=f"s3://{bucket}/artifacts",
        endpoint_url=endpoint_url,
        region_name="us-east-1",
        authorization_ref=AUTHORIZATION_ID,
        target_environment=TARGET_ENVIRONMENT,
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
        max_storage_mb=16,
    )


def _namespace_policy() -> ObjectStoreNamespacePolicy:
    return ObjectStoreNamespacePolicy(
        namespace_id=NAMESPACE_ID,
        allowed_prefixes=("raw/",),
        max_object_bytes=1024,
    )


def _write_request(
    profile: ObjectStoreProfile,
    ticket: AuthorizationTicketModel,
    *,
    retain_until: datetime = RETAIN_UNTIL,
) -> ObjectStoreWriteRequest:
    return ObjectStoreWriteRequest(
        profile=profile,
        namespace_policy=_namespace_policy(),
        object_key=OBJECT_KEY,
        content=CONTENT,
        media_type="text/plain",
        role=ArtifactRole.INPUT,
        producer_ref="task.prom-t0026.integration",
        producing_run_id="run.prom-t0026.integration",
        authorization_ticket=ticket,
        operator="yangz / Codex",
        purpose="PROM-T0026 S3 retention and rollback validation",
        idempotency_key=f"{NAMESPACE_ID}:{OBJECT_KEY}",
        authorization_command=_write_command(),
        retain_until=retain_until,
    )


def _read_request(
    profile: ObjectStoreProfile,
    *,
    manifest_sha256: str,
    object_version_id: str,
    manifest_version_id: str,
) -> ObjectStoreReadRequest:
    return ObjectStoreReadRequest(
        profile=profile,
        namespace_policy=_namespace_policy(),
        object_key=OBJECT_KEY,
        expected_sha256=CONTENT_SHA256,
        expected_manifest_sha256=manifest_sha256,
        object_version_id=object_version_id,
        manifest_version_id=manifest_version_id,
    )


def _ticket(
    *,
    allowed_actions: list[str] | None = None,
    allowed_commands: list[str] | None = None,
) -> AuthorizationTicketModel:
    return issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id=AUTHORIZATION_ID,
            approval_decision_ref="operator.yangz.production-first-validation.20260718",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=allowed_actions
            or [
                "object_store.write",
                "object_store.read",
                "object_store.rollback",
            ],
            runner_profile_refs=[PROFILE_ID],
            allowed_commands=allowed_commands
            or [_write_command(), _read_command(), _rollback_command()],
            resource_limits={"storage_bytes": 16 * 1024 * 1024},
            target_environment=TARGET_ENVIRONMENT,
            stop_conditions=[
                "stop on profile, bucket, namespace, checksum, retention, or rollback mismatch"
            ],
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )


def _write_command() -> str:
    return f"object.write:{PROFILE_ID}:{NAMESPACE_ID}:{CONTENT_SHA256}"


def _read_command() -> str:
    return f"object.read:{PROFILE_ID}:{NAMESPACE_ID}:{CONTENT_SHA256}"


def _rollback_command() -> str:
    return f"object.rollback:{PROFILE_ID}:{NAMESPACE_ID}:{CONTENT_SHA256}"


class _InMemoryS3Client:
    def __init__(self) -> None:
        self.versions: dict[tuple[str, str], dict[str, Any]] = {}
        self.latest: dict[str, str] = {}
        self.delete_calls: list[dict[str, Any]] = []
        self._version_counter = 0

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        del Bucket
        version_id = self.latest.get(Key)
        if version_id is None:
            raise _client_error("404", "HeadObject")
        record = self.versions[(Key, version_id)]
        return {
            "VersionId": version_id,
            "ContentLength": len(record["body"]),
            "ContentType": record["content_type"],
            "Metadata": record["metadata"],
        }

    def put_object(self, **kwargs: Any) -> dict[str, Any]:
        body = bytes(kwargs["Body"])
        digest_b64 = base64.b64encode(sha256(body).digest()).decode("ascii")
        assert kwargs["ChecksumSHA256"] == digest_b64
        assert kwargs["ObjectLockMode"] == "GOVERNANCE"
        self._version_counter += 1
        version_id = f"version-{self._version_counter}"
        key = str(kwargs["Key"])
        self.versions[(key, version_id)] = {
            "body": body,
            "content_type": kwargs["ContentType"],
            "metadata": dict(kwargs["Metadata"]),
            "retention": {
                "Mode": kwargs["ObjectLockMode"],
                "RetainUntilDate": kwargs["ObjectLockRetainUntilDate"],
            },
        }
        self.latest[key] = version_id
        return {"ChecksumSHA256": digest_b64, "VersionId": version_id}

    def get_object(self, *, Bucket: str, Key: str, VersionId: str) -> dict[str, Any]:
        del Bucket
        try:
            record = self.versions[(Key, VersionId)]
        except KeyError as exc:
            raise _client_error("NoSuchVersion", "GetObject") from exc
        return {
            "Body": BytesIO(record["body"]),
            "ContentLength": len(record["body"]),
            "ContentType": record["content_type"],
            "Metadata": record["metadata"],
            "VersionId": VersionId,
        }

    def get_object_retention(
        self,
        *,
        Bucket: str,
        Key: str,
        VersionId: str,
    ) -> dict[str, Any]:
        del Bucket
        return {"Retention": self.versions[(Key, VersionId)]["retention"]}

    def delete_object(self, **kwargs: Any) -> dict[str, Any]:
        self.delete_calls.append(dict(kwargs))
        if kwargs.get("BypassGovernanceRetention") is not True:
            raise _client_error("AccessDenied", "DeleteObject")
        key = str(kwargs["Key"])
        version_id = str(kwargs["VersionId"])
        self.versions.pop((key, version_id))
        if self.latest.get(key) == version_id:
            self.latest.pop(key)
        return {"VersionId": version_id}


def _client_error(code: str, operation: str) -> ClientError:
    return ClientError(
        {"Error": {"Code": code, "Message": code}},
        operation,
    )
