from __future__ import annotations

import base64
import os
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any, cast
from urllib.parse import quote, urlsplit

import boto3  # type: ignore[import-untyped]
from botocore.config import Config  # type: ignore[import-untyped]
from botocore.exceptions import ClientError  # type: ignore[import-untyped]
from chem_compute_core.authorization import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationReceiptJournal,
    AuthorizationTicketModel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import DomainRef, GateResult, GateStatus, SecretRef, Severity
from pydantic import ValidationError

from chem_compute_core import (
    ARTIFACT_STORE_CONTRACT_VERSION,
    ArtifactStoreError,
    ArtifactStoreIntegrityError,
    ArtifactStoreNotFoundError,
    ObjectStoreArtifactMetadata,
    ObjectStoreBackend,
    ObjectStoreProfile,
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
    ObjectStoreRetentionMode,
    ObjectStoreRollbackReceipt,
    ObjectStoreRollbackRequest,
    ObjectStoreRollbackStatus,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    build_denied_object_store_write_receipt,
    evaluate_object_store_write_admission,
)
from chem_compute_ops.local_artifact_store import (
    _artifact_receipt,
    _canonical_manifest_bytes,
)

_ClientFactory = Callable[[ObjectStoreProfile, str, str, str | None], Any]
_SecretResolver = Callable[[SecretRef], str | None]
_NOT_FOUND_CODES = {"404", "NoSuchKey", "NoSuchVersion", "NotFound"}


class S3FileTransfer:
    """Content-verified everyday file copies; no retained-archive qualification.

    Retained submission artifacts continue to use S3ArtifactStoreAdapter below.
    The caller supplies its selected project namespace and persists the receipt.
    """

    def __init__(self, client: Any, bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    def ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in _NOT_FOUND_CODES:
                raise
            region = self.client.meta.region_name
            options = {} if region == "us-east-1" else {
                "CreateBucketConfiguration": {"LocationConstraint": region}}
            self.client.create_bucket(Bucket=self.bucket, **options)

    def put_file(self, source: Any, *, key: str, expected_sha256: str) -> None:
        self.ensure_bucket()
        with source.open("rb") as handle:
            try:
                self.client.put_object(Bucket=self.bucket, Key=key, Body=handle,
                                       IfNoneMatch="*", Metadata={"sha256": expected_sha256})
            except ClientError as exc:
                if exc.response["Error"]["Code"] not in {"PreconditionFailed", "412"}:
                    raise
        self.verify(key, expected_sha256)

    def verify(self, key: str, expected_sha256: str) -> None:
        import hashlib

        response = self.client.get_object(Bucket=self.bucket, Key=key)
        with response["Body"] as body:
            actual = hashlib.file_digest(body, "sha256").hexdigest()
        if actual != expected_sha256:
            raise ArtifactStoreIntegrityError("daily_object_hash_mismatch")

    def download(self, key: str, destination: Any, expected_sha256: str) -> None:
        import hashlib

        self.client.download_file(self.bucket, key, str(destination))
        with destination.open("rb") as handle:
            actual = hashlib.file_digest(handle, "sha256").hexdigest()
        if actual != expected_sha256:
            raise ArtifactStoreIntegrityError("daily_object_hash_mismatch")


class _SecretResolutionError(ValueError):
    pass


class S3ArtifactStoreAdapter:
    contract_version = ARTIFACT_STORE_CONTRACT_VERSION

    def __init__(
        self,
        profile: ObjectStoreProfile,
        *,
        ticket: AuthorizationTicketModel | None,
        operator: str,
        purpose: str,
        client_factory: _ClientFactory | None = None,
        secret_resolver: _SecretResolver | None = None,
    ) -> None:
        if profile.backend != ObjectStoreBackend.S3:
            raise ValueError("S3 artifact-store adapter requires an S3 profile")
        self.profile = profile
        self.profile_id = profile.profile_id
        self.ticket = ticket
        self.operator = operator
        self.purpose = purpose
        self._client_factory = client_factory or _build_boto3_s3_client
        self._secret_resolver = secret_resolver or _environment_secret_resolver
        self._authorization_receipts = AuthorizationReceiptJournal()

    def get_authorization_receipt(
        self, receipt_ref: DomainRef | str
    ) -> AuthorizationEvidenceReceiptModel:
        return self._authorization_receipts.get(receipt_ref)

    def authorization_receipt_refs(self) -> tuple[DomainRef, ...]:
        return tuple(self._authorization_receipts.refs())

    def write(self, request: ObjectStoreWriteRequest) -> ObjectStoreWriteReceipt:
        admission_request = request
        if request.authorization_ticket != self.ticket:
            admission_request = request.model_copy(update={"authorization_ticket": None})
        admission = evaluate_object_store_write_admission(
            admission_request,
            adapter_profile=self.profile,
        )
        self._authorization_receipts.record(admission.authorization_receipt)
        if not admission.allowed:
            return build_denied_object_store_write_receipt(request, admission)

        client = self._client()
        bucket, object_key, manifest_key = _object_location(
            self.profile,
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            content_sha256=admission.content_sha256,
            allowed_prefixes=request.namespace_policy.allowed_prefixes,
            denied_prefixes=request.namespace_policy.denied_prefixes,
        )
        object_version_id = _head_version(client, bucket=bucket, key=object_key)
        manifest_version_id = _head_version(client, bucket=bucket, key=manifest_key)
        if (object_version_id is None) != (manifest_version_id is None):
            raise ArtifactStoreIntegrityError("S3 artifact object and manifest are incomplete")

        if object_version_id is not None and manifest_version_id is not None:
            if request.expected_existing_manifest_sha256 is None:
                raise ArtifactStoreIntegrityError(
                    "existing artifact retry requires the prior manifest hash"
                )
            content, manifest_bytes, metadata = _read_pair(
                client,
                profile=self.profile,
                bucket=bucket,
                object_key=object_key,
                manifest_key=manifest_key,
                object_version_id=object_version_id,
                manifest_version_id=manifest_version_id,
                expected_content_sha256=admission.content_sha256,
                expected_manifest_sha256=request.expected_existing_manifest_sha256,
            )
            _validate_retry_metadata(
                metadata,
                request=request,
                content=content,
                object_key=object_key,
                object_version_id=object_version_id,
            )
            _verify_retention_pair(
                client,
                bucket=bucket,
                object_key=object_key,
                manifest_key=manifest_key,
                object_version_id=object_version_id,
                manifest_version_id=manifest_version_id,
                retain_until=metadata.retain_until,
            )
            return _stored_write_receipt(
                profile=self.profile,
                metadata=metadata,
                manifest_key=manifest_key,
                manifest_version_id=manifest_version_id,
                manifest_sha256=sha256(manifest_bytes).hexdigest(),
                authorization_gate=admission.authorization_gate,
            )

        retain_until = request.retain_until
        if retain_until is None:
            raise ArtifactStoreIntegrityError("S3 retained write requires retain_until")
        object_response = _put_retained_object(
            client,
            bucket=bucket,
            key=object_key,
            content=request.content,
            media_type=request.media_type,
            retain_until=retain_until,
        )
        object_version_id = _required_version_id(object_response, operation="PutObject")
        metadata = ObjectStoreArtifactMetadata(
            profile_id=self.profile_id,
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            object_uri=_s3_uri(bucket, object_key, object_version_id),
            content_sha256=admission.content_sha256,
            byte_size=len(request.content),
            media_type=request.media_type,
            role=request.role,
            producer_ref=request.producer_ref,
            producing_run_id=request.producing_run_id,
            authorization_receipt_ref=admission.authorization_receipt_ref,
            idempotency_key=request.idempotency_key,
            object_version_id=object_version_id,
            retention_mode=ObjectStoreRetentionMode.GOVERNANCE,
            retain_until=retain_until,
        )
        manifest_bytes = _canonical_manifest_bytes(metadata)
        manifest_sha256 = sha256(manifest_bytes).hexdigest()
        manifest_response = _put_retained_object(
            client,
            bucket=bucket,
            key=manifest_key,
            content=manifest_bytes,
            media_type="application/json",
            retain_until=retain_until,
        )
        manifest_version_id = _required_version_id(
            manifest_response,
            operation="PutObject manifest",
        )
        content, persisted_manifest, persisted_metadata = _read_pair(
            client,
            profile=self.profile,
            bucket=bucket,
            object_key=object_key,
            manifest_key=manifest_key,
            object_version_id=object_version_id,
            manifest_version_id=manifest_version_id,
            expected_content_sha256=admission.content_sha256,
            expected_manifest_sha256=manifest_sha256,
        )
        if content != request.content or persisted_manifest != manifest_bytes:
            raise ArtifactStoreIntegrityError("S3 retained write readback mismatch")
        if persisted_metadata != metadata:
            raise ArtifactStoreIntegrityError("S3 artifact metadata readback mismatch")
        _verify_retention_pair(
            client,
            bucket=bucket,
            object_key=object_key,
            manifest_key=manifest_key,
            object_version_id=object_version_id,
            manifest_version_id=manifest_version_id,
            retain_until=retain_until,
        )
        return _stored_write_receipt(
            profile=self.profile,
            metadata=metadata,
            manifest_key=manifest_key,
            manifest_version_id=manifest_version_id,
            manifest_sha256=manifest_sha256,
            authorization_gate=admission.authorization_gate,
        )

    def read(self, request: ObjectStoreReadRequest) -> ObjectStoreReadReceipt:
        if request.profile != self.profile:
            raise ArtifactStoreIntegrityError("artifact-store adapter profile mismatch")
        if request.object_version_id is None or request.manifest_version_id is None:
            raise ArtifactStoreIntegrityError("S3 reads require exact object version IDs")
        allowed, _ = self._authorize(
            action="object_store.read",
            command=_read_command(request),
            authoritative_refs=[
                request.expected_sha256,
                request.expected_manifest_sha256,
                request.object_version_id,
                request.manifest_version_id,
            ],
            requested_resources=None,
        )
        if not allowed:
            raise ArtifactStoreError("S3 artifact read is not authorized")

        client = self._client()
        bucket, object_key, manifest_key = _object_location(
            self.profile,
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            content_sha256=request.expected_sha256,
            allowed_prefixes=request.namespace_policy.allowed_prefixes,
            denied_prefixes=request.namespace_policy.denied_prefixes,
        )
        content, _, metadata = _read_pair(
            client,
            profile=self.profile,
            bucket=bucket,
            object_key=object_key,
            manifest_key=manifest_key,
            object_version_id=request.object_version_id,
            manifest_version_id=request.manifest_version_id,
            expected_content_sha256=request.expected_sha256,
            expected_manifest_sha256=request.expected_manifest_sha256,
        )
        _validate_read_metadata(
            metadata,
            request=request,
            object_key=object_key,
            object_version_id=request.object_version_id,
            content_size=len(content),
        )
        _verify_retention_pair(
            client,
            bucket=bucket,
            object_key=object_key,
            manifest_key=manifest_key,
            object_version_id=request.object_version_id,
            manifest_version_id=request.manifest_version_id,
            retain_until=metadata.retain_until,
        )
        return ObjectStoreReadReceipt(
            profile_id=self.profile_id,
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            object_uri=metadata.object_uri,
            manifest_uri=_s3_uri(bucket, manifest_key, request.manifest_version_id),
            content_sha256=request.expected_sha256,
            manifest_sha256=request.expected_manifest_sha256,
            content=content,
            media_type=metadata.media_type,
            role=metadata.role,
            producer_ref=metadata.producer_ref,
            producing_run_id=metadata.producing_run_id,
            authorization_receipt_ref=metadata.authorization_receipt_ref,
            artifact_receipt=_artifact_receipt(metadata),
            shared_infrastructure_touched=self.profile.shared_infrastructure_allowed,
            object_version_id=request.object_version_id,
            manifest_version_id=request.manifest_version_id,
            retention_mode=metadata.retention_mode,
            retain_until=metadata.retain_until,
            retention_verified=True,
        )

    def rollback(self, request: ObjectStoreRollbackRequest) -> ObjectStoreRollbackReceipt:
        blockers: list[str] = []
        if request.profile != self.profile:
            blockers.append("adapter_profile_mismatch")
        if not request.bypass_governance_retention:
            blockers.append("governance_bypass_required")
        allowed, receipt_ref = self._authorize(
            action="object_store.rollback",
            command=_rollback_command(request),
            authoritative_refs=[
                request.expected_sha256,
                request.expected_manifest_sha256,
                request.object_version_id,
                request.manifest_version_id,
            ],
            requested_resources=None,
        )
        authorization_receipt = self.get_authorization_receipt(receipt_ref)
        blockers.extend(authorization_receipt.blockers)
        unique_blockers = tuple(dict.fromkeys(blockers))
        gate = _rollback_gate(
            authorization_receipt=authorization_receipt,
            blockers=unique_blockers,
        )
        if not allowed or unique_blockers:
            return ObjectStoreRollbackReceipt(
                status=ObjectStoreRollbackStatus.DENIED,
                profile_id=self.profile_id,
                namespace_id=request.namespace_policy.namespace_id,
                object_key=request.object_key,
                object_version_id=request.object_version_id,
                manifest_version_id=request.manifest_version_id,
                authorization_gate=gate,
                authorization_receipt_ref=receipt_ref,
                blockers=unique_blockers,
                persistent_write_scope=self.profile.persistent_write_scope,
            )

        client = self._client()
        bucket, object_key, manifest_key = _object_location(
            self.profile,
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            content_sha256=request.expected_sha256,
            allowed_prefixes=request.namespace_policy.allowed_prefixes,
            denied_prefixes=request.namespace_policy.denied_prefixes,
        )
        _, _, metadata = _read_pair(
            client,
            profile=self.profile,
            bucket=bucket,
            object_key=object_key,
            manifest_key=manifest_key,
            object_version_id=request.object_version_id,
            manifest_version_id=request.manifest_version_id,
            expected_content_sha256=request.expected_sha256,
            expected_manifest_sha256=request.expected_manifest_sha256,
        )
        _verify_retention_pair(
            client,
            bucket=bucket,
            object_key=object_key,
            manifest_key=manifest_key,
            object_version_id=request.object_version_id,
            manifest_version_id=request.manifest_version_id,
            retain_until=metadata.retain_until,
        )
        deleted: list[str] = []
        for key, version_id in (
            (manifest_key, request.manifest_version_id),
            (object_key, request.object_version_id),
        ):
            try:
                client.delete_object(
                    Bucket=bucket,
                    Key=key,
                    VersionId=version_id,
                    BypassGovernanceRetention=True,
                )
                deleted.append(version_id)
            except ClientError as exc:
                return ObjectStoreRollbackReceipt(
                    status=ObjectStoreRollbackStatus.FAILED,
                    profile_id=self.profile_id,
                    namespace_id=request.namespace_policy.namespace_id,
                    object_key=request.object_key,
                    object_version_id=request.object_version_id,
                    manifest_version_id=request.manifest_version_id,
                    authorization_gate=gate,
                    authorization_receipt_ref=receipt_ref,
                    rollback_performed=bool(deleted),
                    deleted_version_ids=tuple(deleted),
                    blockers=("s3_version_delete_failed",),
                    failure_class=_client_error_code(exc),
                    shared_infrastructure_touched=self.profile.shared_infrastructure_allowed,
                    persistent_write_scope=self.profile.persistent_write_scope,
                )
        if _version_exists(
            client,
            bucket=bucket,
            key=manifest_key,
            version_id=request.manifest_version_id,
        ) or _version_exists(
            client,
            bucket=bucket,
            key=object_key,
            version_id=request.object_version_id,
        ):
            return ObjectStoreRollbackReceipt(
                status=ObjectStoreRollbackStatus.FAILED,
                profile_id=self.profile_id,
                namespace_id=request.namespace_policy.namespace_id,
                object_key=request.object_key,
                object_version_id=request.object_version_id,
                manifest_version_id=request.manifest_version_id,
                authorization_gate=gate,
                authorization_receipt_ref=receipt_ref,
                rollback_performed=True,
                deleted_version_ids=tuple(deleted),
                blockers=("s3_version_delete_readback_failed",),
                failure_class="rollback_readback_failed",
                shared_infrastructure_touched=self.profile.shared_infrastructure_allowed,
                persistent_write_scope=self.profile.persistent_write_scope,
            )
        return ObjectStoreRollbackReceipt(
            status=ObjectStoreRollbackStatus.ROLLED_BACK,
            profile_id=self.profile_id,
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            object_version_id=request.object_version_id,
            manifest_version_id=request.manifest_version_id,
            authorization_gate=gate,
            authorization_receipt_ref=receipt_ref,
            rollback_performed=True,
            deleted_version_ids=tuple(deleted),
            shared_infrastructure_touched=self.profile.shared_infrastructure_allowed,
            persistent_write_scope=self.profile.persistent_write_scope,
        )

    def _authorize(
        self,
        *,
        action: str,
        command: str,
        authoritative_refs: list[str],
        requested_resources: dict[str, int | float] | None,
    ) -> tuple[bool, DomainRef]:
        ticket = self.ticket
        if ticket is not None and ticket.authorization_ticket_id != self.profile.authorization_ref:
            ticket = None
        evaluation = evaluate_authorization_ticket_for_side_effect(
            ticket,
            action=action,
            target_environment=self.profile.target_environment,
            operator=self.operator,
            purpose=self.purpose,
            authoritative_refs=authoritative_refs,
            runner_profile_ref=self.profile_id,
            command=command,
            requested_resources=requested_resources,
        )
        receipt_ref = self._authorization_receipts.record(evaluation.receipt)
        return evaluation.gate.status == GateStatus.PASS, receipt_ref

    def _client(self) -> Any:
        access_ref = self.profile.access_key_secret_ref
        secret_ref = self.profile.secret_key_secret_ref
        if access_ref is None or secret_ref is None:
            raise _SecretResolutionError("S3 profile is missing credential refs")
        access_key = self._secret_resolver(access_ref)
        secret_key = self._secret_resolver(secret_ref)
        session_token = None
        if self.profile.session_token_secret_ref is not None:
            session_token = self._secret_resolver(self.profile.session_token_secret_ref)
        if not access_key or not secret_key:
            raise _SecretResolutionError("S3 credential environment variables are missing")
        if self.profile.session_token_secret_ref is not None and not session_token:
            raise _SecretResolutionError("S3 session-token environment variable is missing")
        return self._client_factory(self.profile, access_key, secret_key, session_token)


def _environment_secret_resolver(ref: SecretRef) -> str | None:
    return os.getenv(ref.env_var)


def _build_boto3_s3_client(
    profile: ObjectStoreProfile,
    access_key: str,
    secret_key: str,
    session_token: str | None,
) -> Any:
    endpoint_scheme = urlsplit(profile.endpoint_url).scheme if profile.endpoint_url else "https"
    return boto3.session.Session().client(
        "s3",
        region_name=profile.region_name,
        endpoint_url=profile.endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        aws_session_token=session_token,
        use_ssl=endpoint_scheme == "https",
        verify=profile.verify_tls,
        config=Config(
            signature_version="s3v4",
            connect_timeout=profile.connect_timeout_seconds,
            read_timeout=profile.read_timeout_seconds,
            retries={"max_attempts": 3, "mode": "standard"},
            s3={"addressing_style": profile.addressing_style},
        ),
    )


def _object_location(
    profile: ObjectStoreProfile,
    *,
    namespace_id: str,
    object_key: str,
    content_sha256: str,
    allowed_prefixes: tuple[str, ...],
    denied_prefixes: tuple[str, ...],
) -> tuple[str, str, str]:
    if not any(object_key.startswith(prefix) for prefix in allowed_prefixes):
        raise ArtifactStoreIntegrityError("artifact object key prefix is not allowed")
    if any(object_key.startswith(prefix) for prefix in denied_prefixes):
        raise ArtifactStoreIntegrityError("artifact object key prefix is denied")
    parsed = urlsplit(profile.base_uri)
    root = parsed.path.strip("/")
    relative = "/".join(
        part
        for part in (
            root,
            namespace_id,
            "sha256",
            content_sha256[:2],
            content_sha256,
            object_key,
        )
        if part
    )
    return parsed.netloc, relative, f"{relative}.metadata.json"


def _put_retained_object(
    client: Any,
    *,
    bucket: str,
    key: str,
    content: bytes,
    media_type: str,
    retain_until: datetime,
) -> dict[str, Any]:
    digest = sha256(content).digest()
    digest_hex = digest.hex()
    digest_b64 = base64.b64encode(digest).decode("ascii")
    response = cast(
        dict[str, Any],
        client.put_object(
            Bucket=bucket,
            Key=key,
            Body=content,
            ContentType=media_type,
            ChecksumSHA256=digest_b64,
            Metadata={
                "chem-compute-contract": ARTIFACT_STORE_CONTRACT_VERSION,
                "chem-compute-sha256": digest_hex,
            },
            ObjectLockMode=ObjectStoreRetentionMode.GOVERNANCE.value,
            ObjectLockRetainUntilDate=retain_until,
        ),
    )
    response_checksum = response.get("ChecksumSHA256")
    if response_checksum is not None and response_checksum != digest_b64:
        raise ArtifactStoreIntegrityError("S3 put response checksum mismatch")
    return response


def _read_pair(
    client: Any,
    *,
    profile: ObjectStoreProfile,
    bucket: str,
    object_key: str,
    manifest_key: str,
    object_version_id: str,
    manifest_version_id: str,
    expected_content_sha256: str,
    expected_manifest_sha256: str,
) -> tuple[bytes, bytes, ObjectStoreArtifactMetadata]:
    content_response = _get_version(
        client,
        bucket=bucket,
        key=object_key,
        version_id=object_version_id,
    )
    content = _response_body(content_response)
    if sha256(content).hexdigest() != expected_content_sha256:
        raise ArtifactStoreIntegrityError("S3 artifact content hash mismatch")
    if content_response.get("Metadata", {}).get("chem-compute-sha256") != (expected_content_sha256):
        raise ArtifactStoreIntegrityError("S3 artifact checksum metadata mismatch")

    manifest_response = _get_version(
        client,
        bucket=bucket,
        key=manifest_key,
        version_id=manifest_version_id,
    )
    manifest_bytes = _response_body(manifest_response)
    if sha256(manifest_bytes).hexdigest() != expected_manifest_sha256:
        raise ArtifactStoreIntegrityError("S3 artifact manifest hash mismatch")
    if manifest_response.get("Metadata", {}).get("chem-compute-sha256") != (
        expected_manifest_sha256
    ):
        raise ArtifactStoreIntegrityError("S3 manifest checksum metadata mismatch")
    try:
        metadata = ObjectStoreArtifactMetadata.model_validate_json(manifest_bytes)
    except (ValidationError, ValueError) as exc:
        raise ArtifactStoreIntegrityError("S3 artifact metadata manifest is invalid") from exc
    if manifest_bytes != _canonical_manifest_bytes(metadata):
        raise ArtifactStoreIntegrityError("S3 artifact metadata manifest is not canonical")
    if metadata.profile_id != profile.profile_id:
        raise ArtifactStoreIntegrityError("S3 artifact metadata profile mismatch")
    return content, manifest_bytes, metadata


def _validate_retry_metadata(
    metadata: ObjectStoreArtifactMetadata,
    *,
    request: ObjectStoreWriteRequest,
    content: bytes,
    object_key: str,
    object_version_id: str,
) -> None:
    expected = {
        "profile_id": request.profile.profile_id,
        "namespace_id": request.namespace_policy.namespace_id,
        "object_key": request.object_key,
        "object_uri": _s3_uri(
            urlsplit(request.profile.base_uri).netloc, object_key, object_version_id
        ),
        "content_sha256": sha256(content).hexdigest(),
        "byte_size": len(content),
        "media_type": request.media_type,
        "role": str(request.role),
        "producer_ref": request.producer_ref,
        "producing_run_id": request.producing_run_id,
        "idempotency_key": request.idempotency_key,
        "object_version_id": object_version_id,
        "retention_mode": ObjectStoreRetentionMode.GOVERNANCE,
        "retain_until": request.retain_until,
    }
    actual = {
        "profile_id": metadata.profile_id,
        "namespace_id": metadata.namespace_id,
        "object_key": metadata.object_key,
        "object_uri": metadata.object_uri,
        "content_sha256": metadata.content_sha256,
        "byte_size": metadata.byte_size,
        "media_type": metadata.media_type,
        "role": str(metadata.role),
        "producer_ref": metadata.producer_ref,
        "producing_run_id": metadata.producing_run_id,
        "idempotency_key": metadata.idempotency_key,
        "object_version_id": metadata.object_version_id,
        "retention_mode": metadata.retention_mode,
        "retain_until": metadata.retain_until,
    }
    if actual != expected:
        raise ArtifactStoreIntegrityError("immutable S3 artifact retry mismatch")


def _validate_read_metadata(
    metadata: ObjectStoreArtifactMetadata,
    *,
    request: ObjectStoreReadRequest,
    object_key: str,
    object_version_id: str,
    content_size: int,
) -> None:
    expected = {
        "profile_id": request.profile.profile_id,
        "namespace_id": request.namespace_policy.namespace_id,
        "object_key": request.object_key,
        "object_uri": _s3_uri(
            urlsplit(request.profile.base_uri).netloc,
            object_key,
            object_version_id,
        ),
        "content_sha256": request.expected_sha256,
        "byte_size": content_size,
        "object_version_id": object_version_id,
    }
    actual = {
        "profile_id": metadata.profile_id,
        "namespace_id": metadata.namespace_id,
        "object_key": metadata.object_key,
        "object_uri": metadata.object_uri,
        "content_sha256": metadata.content_sha256,
        "byte_size": metadata.byte_size,
        "object_version_id": metadata.object_version_id,
    }
    if actual != expected:
        raise ArtifactStoreIntegrityError("S3 artifact metadata does not match object")


def _verify_retention_pair(
    client: Any,
    *,
    bucket: str,
    object_key: str,
    manifest_key: str,
    object_version_id: str,
    manifest_version_id: str,
    retain_until: datetime | None,
) -> None:
    if retain_until is None:
        raise ArtifactStoreIntegrityError("S3 artifact retention metadata is missing")
    for key, version_id in (
        (object_key, object_version_id),
        (manifest_key, manifest_version_id),
    ):
        response = client.get_object_retention(
            Bucket=bucket,
            Key=key,
            VersionId=version_id,
        )
        retention = response.get("Retention", {})
        if retention.get("Mode") != ObjectStoreRetentionMode.GOVERNANCE.value:
            raise ArtifactStoreIntegrityError("S3 object retention mode mismatch")
        actual_until = retention.get("RetainUntilDate")
        if not isinstance(actual_until, datetime) or not _same_instant(
            actual_until,
            retain_until,
        ):
            raise ArtifactStoreIntegrityError("S3 object retention timestamp mismatch")


def _stored_write_receipt(
    *,
    profile: ObjectStoreProfile,
    metadata: ObjectStoreArtifactMetadata,
    manifest_key: str,
    manifest_version_id: str,
    manifest_sha256: str,
    authorization_gate: GateResult,
) -> ObjectStoreWriteReceipt:
    return ObjectStoreWriteReceipt(
        status=ObjectStoreWriteStatus.STORED,
        profile_id=metadata.profile_id,
        namespace_id=metadata.namespace_id,
        object_key=metadata.object_key,
        object_uri=metadata.object_uri,
        manifest_uri=_s3_uri(
            urlsplit(profile.base_uri).netloc,
            manifest_key,
            manifest_version_id,
        ),
        manifest_sha256=manifest_sha256,
        content_sha256=metadata.content_sha256,
        byte_size=metadata.byte_size,
        producer_ref=metadata.producer_ref,
        artifact_receipt=_artifact_receipt(metadata),
        authorization_gate=authorization_gate,
        authorization_receipt_ref=metadata.authorization_receipt_ref,
        shared_infrastructure_touched=profile.shared_infrastructure_allowed,
        persistent_write_scope=profile.persistent_write_scope,
        object_version_id=metadata.object_version_id,
        manifest_version_id=manifest_version_id,
        retention_mode=metadata.retention_mode,
        retain_until=metadata.retain_until,
        retention_verified=True,
    )


def _rollback_gate(
    *,
    authorization_receipt: AuthorizationEvidenceReceiptModel,
    blockers: tuple[str, ...],
) -> GateResult:
    if authorization_receipt.gate_status == GateStatus.PASS and not blockers:
        return GateResult(
            gate_id="core.object_store.rollback",
            status=GateStatus.PASS,
            severity=Severity.HIGH,
            message="Exact-version object-store rollback authorized.",
            evidence_refs=[authorization_receipt.ref().ref_id],
        )
    return GateResult(
        gate_id="core.object_store.rollback",
        status=GateStatus.FAIL,
        severity=Severity.HIGH,
        message="Object-store rollback denied.",
        evidence_refs=[authorization_receipt.ref().ref_id],
        blockers=list(blockers),
        recommendations=["Use an exact-version authorized GOVERNANCE rollback request."],
    )


def _head_version(client: Any, *, bucket: str, key: str) -> str | None:
    try:
        response = client.head_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        if _client_error_code(exc) in _NOT_FOUND_CODES:
            return None
        raise ArtifactStoreError("S3 head_object failed") from exc
    version_id = response.get("VersionId")
    if not isinstance(version_id, str) or not version_id:
        raise ArtifactStoreIntegrityError("S3 object version ID is missing")
    return version_id


def _get_version(
    client: Any,
    *,
    bucket: str,
    key: str,
    version_id: str,
) -> dict[str, Any]:
    try:
        return cast(
            dict[str, Any],
            client.get_object(Bucket=bucket, Key=key, VersionId=version_id),
        )
    except ClientError as exc:
        if _client_error_code(exc) in _NOT_FOUND_CODES:
            raise ArtifactStoreNotFoundError(f"S3 object version is missing: {key}") from exc
        raise ArtifactStoreError("S3 get_object failed") from exc


def _version_exists(
    client: Any,
    *,
    bucket: str,
    key: str,
    version_id: str,
) -> bool:
    try:
        client.get_object(Bucket=bucket, Key=key, VersionId=version_id)
    except ClientError as exc:
        if _client_error_code(exc) in _NOT_FOUND_CODES:
            return False
        raise ArtifactStoreError("S3 rollback readback failed") from exc
    return True


def _response_body(response: dict[str, Any]) -> bytes:
    body = response.get("Body")
    if body is None or not hasattr(body, "read"):
        raise ArtifactStoreIntegrityError("S3 response body is missing")
    content = body.read()
    if not isinstance(content, bytes):
        raise ArtifactStoreIntegrityError("S3 response body must be bytes")
    close = getattr(body, "close", None)
    if callable(close):
        close()
    return content


def _required_version_id(response: dict[str, Any], *, operation: str) -> str:
    version_id = response.get("VersionId")
    if not isinstance(version_id, str) or not version_id:
        raise ArtifactStoreIntegrityError(f"{operation} did not return a version ID")
    return version_id


def _s3_uri(bucket: str, key: str, version_id: str) -> str:
    return f"s3://{bucket}/{key}?versionId={quote(version_id, safe='')}"


def _read_command(request: ObjectStoreReadRequest) -> str:
    return (
        f"object.read:{request.profile.profile_id}:"
        f"{request.namespace_policy.namespace_id}:{request.expected_sha256}"
    )


def _rollback_command(request: ObjectStoreRollbackRequest) -> str:
    return (
        f"object.rollback:{request.profile.profile_id}:"
        f"{request.namespace_policy.namespace_id}:{request.expected_sha256}"
    )


def _client_error_code(exc: ClientError) -> str:
    return str(exc.response.get("Error", {}).get("Code", "unknown"))


def _same_instant(left: datetime, right: datetime) -> bool:
    return abs((left.astimezone(UTC) - right.astimezone(UTC)).total_seconds()) < 1
