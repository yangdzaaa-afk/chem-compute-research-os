from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Protocol, runtime_checkable
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.authorization import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationTicketModel,
    SideEffectLevel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    DomainRef,
    GateResult,
    GateStatus,
    SecretRef,
    Severity,
)
from chem_compute_core.lifecycle_events import StoragePlane

ARTIFACT_STORE_CONTRACT_VERSION = "chem_compute_core.artifact_store.v1"
_ARTIFACT_STORE_CONTRACT_VERSION_PATTERN = "^chem_compute_core\\.artifact_store\\.v1$"
_SAFE_S3_BUCKET = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")


class ArtifactStoreError(RuntimeError):
    """Base error for artifact-store read and integrity failures."""


class ArtifactStoreNotFoundError(ArtifactStoreError):
    """Raised when a requested object or its metadata manifest is absent."""


class ArtifactStoreIntegrityError(ArtifactStoreError):
    """Raised when immutable object bytes or metadata fail verification."""


class ObjectStoreBackend(StrEnum):
    LOCAL_FILE = "local_file"
    S3 = "s3"


class ObjectStoreWriteStatus(StrEnum):
    STORED = "stored"
    DENIED = "denied"


class ObjectStoreRetentionMode(StrEnum):
    GOVERNANCE = "GOVERNANCE"


class ObjectStoreRollbackStatus(StrEnum):
    DENIED = "denied"
    ROLLED_BACK = "rolled_back"
    FAILED = "failed"


class ObjectStoreProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile_id: str = Field(min_length=1)
    backend: ObjectStoreBackend
    base_uri: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    target_environment: str = Field(default="local", min_length=1)
    storage_plane: StoragePlane = StoragePlane.S3
    local_only: bool = True
    shared_infrastructure_allowed: bool = False
    persistent_write_scope: str = "local_object_store_only"
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P3
    max_storage_mb: float = Field(default=50.0, gt=0)
    endpoint_url: str | None = None
    region_name: str = Field(default="us-east-1", min_length=1)
    access_key_secret_ref: SecretRef | None = None
    secret_key_secret_ref: SecretRef | None = None
    session_token_secret_ref: SecretRef | None = None
    verify_tls: bool = True
    addressing_style: str = "path"
    connect_timeout_seconds: int = Field(default=10, ge=1, le=60)
    read_timeout_seconds: int = Field(default=30, ge=1, le=300)
    object_lock_required: bool = False
    versioning_required: bool = False
    retention_mode: ObjectStoreRetentionMode | None = None

    @model_validator(mode="after")
    def validate_profile_boundary(self) -> ObjectStoreProfile:
        if self.storage_plane != StoragePlane.S3:
            raise ValueError("object store profiles must target the object payload plane")
        if self.backend == ObjectStoreBackend.LOCAL_FILE:
            if not self.base_uri.startswith("file://"):
                raise ValueError("local object store profiles require file:// base_uri")
            if not Path(self.base_uri.removeprefix("file://")).is_absolute():
                raise ValueError("local object store profiles require an absolute base path")
            if self.shared_infrastructure_allowed:
                raise ValueError("local object store cannot allow shared infrastructure")
            if not self.local_only:
                raise ValueError("local object store profiles must be local_only")
            if self.persistent_write_scope != "local_object_store_only":
                raise ValueError(
                    "local object store profiles must use local_object_store_only scope"
                )
            if any(
                value is not None
                for value in (
                    self.endpoint_url,
                    self.access_key_secret_ref,
                    self.secret_key_secret_ref,
                    self.session_token_secret_ref,
                    self.retention_mode,
                )
            ):
                raise ValueError("local object store profiles cannot bind S3 settings")
            if self.object_lock_required or self.versioning_required:
                raise ValueError("local object store profiles cannot require S3 locking")
        else:
            parsed_base = urlsplit(self.base_uri)
            bucket = parsed_base.netloc
            if (
                parsed_base.scheme != "s3"
                or _SAFE_S3_BUCKET.fullmatch(bucket) is None
                or parsed_base.query
                or parsed_base.fragment
            ):
                raise ValueError("s3 object store profiles require a safe s3:// bucket URI")
            if _has_unsafe_path_parts(parsed_base.path.strip("/")):
                raise ValueError("s3 object store base prefixes cannot contain unsafe parts")
            if self.local_only:
                raise ValueError("s3 object store profiles cannot be local_only")
            if self.persistent_write_scope != "s3_namespace_only":
                raise ValueError("s3 object store profiles must use s3_namespace_only scope")
            if self.requested_side_effect_level not in {
                SideEffectLevel.P4,
                SideEffectLevel.P5,
                SideEffectLevel.P6,
            }:
                raise ValueError("s3 object store profiles require a P4+ side-effect level")
            if self.access_key_secret_ref is None or self.secret_key_secret_ref is None:
                raise ValueError("s3 object store profiles require credential SecretRef values")
            credential_env_vars = {
                self.access_key_secret_ref.env_var,
                self.secret_key_secret_ref.env_var,
            }
            if self.session_token_secret_ref is not None:
                credential_env_vars.add(self.session_token_secret_ref.env_var)
            expected_ref_count = 3 if self.session_token_secret_ref is not None else 2
            if len(credential_env_vars) != expected_ref_count:
                raise ValueError("s3 credential refs must use distinct environment variables")
            if not self.object_lock_required or not self.versioning_required:
                raise ValueError("s3 profiles require object locking and versioning")
            if self.retention_mode != ObjectStoreRetentionMode.GOVERNANCE:
                raise ValueError("s3 profiles require GOVERNANCE retention")
            if self.addressing_style not in {"path", "virtual"}:
                raise ValueError("s3 addressing_style must be path or virtual")
            if self.endpoint_url is None:
                if not self.shared_infrastructure_allowed:
                    raise ValueError("isolated s3 profiles require an explicit endpoint_url")
            else:
                parsed_endpoint = urlsplit(self.endpoint_url)
                if (
                    parsed_endpoint.scheme not in {"http", "https"}
                    or parsed_endpoint.hostname is None
                    or parsed_endpoint.username is not None
                    or parsed_endpoint.password is not None
                    or parsed_endpoint.query
                    or parsed_endpoint.fragment
                    or parsed_endpoint.path not in {"", "/"}
                ):
                    raise ValueError("s3 endpoint_url must be a credential-free service root")
                if self.shared_infrastructure_allowed:
                    if parsed_endpoint.scheme != "https" or not self.verify_tls:
                        raise ValueError("shared s3 profiles require verified HTTPS")
                elif parsed_endpoint.hostname not in {"127.0.0.1", "::1", "localhost"}:
                    raise ValueError("isolated s3 profiles must use a loopback endpoint")
        return self


class ObjectStoreNamespacePolicy(BaseModel):
    model_config = ConfigDict(frozen=True)

    namespace_id: str = Field(min_length=1)
    allowed_prefixes: tuple[str, ...] = Field(min_length=1)
    denied_prefixes: tuple[str, ...] = ()
    max_object_bytes: int = Field(gt=0)
    content_addressed_required: bool = True
    overwrite_allowed: bool = False

    @model_validator(mode="after")
    def validate_prefixes(self) -> ObjectStoreNamespacePolicy:
        if (
            "/" in self.namespace_id
            or "\\" in self.namespace_id
            or _has_unsafe_path_parts(self.namespace_id)
        ):
            raise ValueError("object store namespace must be one safe path segment")
        for prefix in (*self.allowed_prefixes, *self.denied_prefixes):
            if not prefix or prefix.startswith("/") or "\\" in prefix:
                raise ValueError("object store prefixes must be relative POSIX paths")
            if _has_unsafe_path_parts(prefix):
                raise ValueError("object store prefixes cannot contain unsafe path parts")
        return self


class ObjectStoreWriteRequest(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    profile: ObjectStoreProfile
    namespace_policy: ObjectStoreNamespacePolicy
    object_key: str = Field(min_length=1)
    content: bytes = Field(min_length=1)
    media_type: str = Field(min_length=1)
    role: ArtifactRole | str
    producer_ref: str = Field(min_length=1)
    producing_run_id: str | None = None
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)
    authorization_command: str | None = None
    retain_until: datetime | None = None
    expected_existing_manifest_sha256: str | None = None

    @field_validator("expected_existing_manifest_sha256")
    @classmethod
    def validate_existing_manifest_digest(cls, value: str | None) -> str | None:
        return _validated_sha256(value) if value is not None else None

    @field_validator("retain_until")
    @classmethod
    def validate_retain_until(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("retain_until must include a timezone")
        return value


class ObjectStoreReadRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile: ObjectStoreProfile
    namespace_policy: ObjectStoreNamespacePolicy
    object_key: str = Field(min_length=1)
    expected_sha256: str
    expected_manifest_sha256: str
    object_version_id: str | None = None
    manifest_version_id: str | None = None

    @field_validator("expected_sha256", "expected_manifest_sha256")
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _validated_sha256(value)


class ObjectStoreWriteAdmission(BaseModel):
    model_config = ConfigDict(frozen=True)

    allowed: bool
    content_sha256: str
    authorization_gate: GateResult
    authorization_receipt_ref: DomainRef
    authorization_receipt: AuthorizationEvidenceReceiptModel
    blockers: tuple[str, ...] = ()


class ObjectStoreArtifactMetadata(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = Field(
        default=ARTIFACT_STORE_CONTRACT_VERSION,
        pattern=_ARTIFACT_STORE_CONTRACT_VERSION_PATTERN,
    )
    profile_id: str = Field(min_length=1)
    namespace_id: str = Field(min_length=1)
    object_key: str = Field(min_length=1)
    object_uri: str = Field(min_length=1)
    content_sha256: str
    byte_size: int = Field(ge=0)
    media_type: str = Field(min_length=1)
    role: ArtifactRole | str
    producer_ref: str = Field(min_length=1)
    producing_run_id: str | None = None
    authorization_receipt_ref: DomainRef
    idempotency_key: str = Field(min_length=1)
    object_version_id: str | None = None
    retention_mode: ObjectStoreRetentionMode | None = None
    retain_until: datetime | None = None

    @field_validator("content_sha256")
    @classmethod
    def validate_content_digest(cls, value: str) -> str:
        return _validated_sha256(value)

    @field_validator("authorization_receipt_ref")
    @classmethod
    def validate_authorization_receipt_ref(cls, value: DomainRef) -> DomainRef:
        if value.ref_type != "authorization_receipt":
            raise ValueError("authorization receipt ref_type is required")
        prefix = "authorization.receipt.v1."
        if not value.ref_id.startswith(prefix):
            raise ValueError("authorization receipt ref_id must use the v1 prefix")
        _validated_sha256(value.ref_id.removeprefix(prefix))
        return value

    @model_validator(mode="after")
    def validate_retention_metadata(self) -> ObjectStoreArtifactMetadata:
        retention_values = (
            self.object_version_id,
            self.retention_mode,
            self.retain_until,
        )
        if any(value is not None for value in retention_values) and not all(
            value is not None for value in retention_values
        ):
            raise ValueError("S3 artifact retention metadata must be complete")
        if self.retain_until is not None and self.retain_until.utcoffset() is None:
            raise ValueError("artifact retain_until must include a timezone")
        return self


class ObjectStoreWriteReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = Field(
        default=ARTIFACT_STORE_CONTRACT_VERSION,
        pattern=_ARTIFACT_STORE_CONTRACT_VERSION_PATTERN,
    )
    status: ObjectStoreWriteStatus
    profile_id: str = Field(min_length=1)
    namespace_id: str = Field(min_length=1)
    object_key: str = Field(min_length=1)
    object_uri: str | None = None
    manifest_uri: str | None = None
    manifest_sha256: str | None = None
    content_sha256: str = Field(min_length=64, max_length=64)
    byte_size: int = Field(ge=0)
    producer_ref: str = Field(min_length=1)
    artifact_receipt: ArtifactReceipt | None = None
    authorization_gate: GateResult
    authorization_receipt_ref: DomainRef
    blockers: tuple[str, ...] = ()
    shared_infrastructure_touched: bool = False
    persistent_write_scope: str = "local_object_store_only"
    object_version_id: str | None = None
    manifest_version_id: str | None = None
    retention_mode: ObjectStoreRetentionMode | None = None
    retain_until: datetime | None = None
    retention_verified: bool = False

    @field_validator("content_sha256", "manifest_sha256")
    @classmethod
    def validate_receipt_digest(cls, value: str | None) -> str | None:
        return _validated_sha256(value) if value is not None else None


class ObjectStoreReadReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = Field(
        default=ARTIFACT_STORE_CONTRACT_VERSION,
        pattern=_ARTIFACT_STORE_CONTRACT_VERSION_PATTERN,
    )
    profile_id: str = Field(min_length=1)
    namespace_id: str = Field(min_length=1)
    object_key: str = Field(min_length=1)
    object_uri: str = Field(min_length=1)
    manifest_uri: str = Field(min_length=1)
    content_sha256: str
    manifest_sha256: str
    content: bytes
    media_type: str = Field(min_length=1)
    role: ArtifactRole | str
    producer_ref: str = Field(min_length=1)
    producing_run_id: str | None = None
    authorization_receipt_ref: DomainRef
    artifact_receipt: ArtifactReceipt
    integrity_verified: bool = True
    shared_infrastructure_touched: bool = False
    object_version_id: str | None = None
    manifest_version_id: str | None = None
    retention_mode: ObjectStoreRetentionMode | None = None
    retain_until: datetime | None = None
    retention_verified: bool = False

    @field_validator("content_sha256", "manifest_sha256")
    @classmethod
    def validate_read_digest(cls, value: str) -> str:
        return _validated_sha256(value)


class ObjectStoreRollbackRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile: ObjectStoreProfile
    namespace_policy: ObjectStoreNamespacePolicy
    object_key: str = Field(min_length=1)
    expected_sha256: str
    expected_manifest_sha256: str
    object_version_id: str = Field(min_length=1)
    manifest_version_id: str = Field(min_length=1)
    bypass_governance_retention: bool = False

    @field_validator("expected_sha256", "expected_manifest_sha256")
    @classmethod
    def validate_rollback_digest(cls, value: str) -> str:
        return _validated_sha256(value)


class ObjectStoreRollbackReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: ObjectStoreRollbackStatus
    profile_id: str = Field(min_length=1)
    namespace_id: str = Field(min_length=1)
    object_key: str = Field(min_length=1)
    object_version_id: str = Field(min_length=1)
    manifest_version_id: str = Field(min_length=1)
    authorization_gate: GateResult
    authorization_receipt_ref: DomainRef
    rollback_performed: bool = False
    deleted_version_ids: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()
    failure_class: str | None = None
    shared_infrastructure_touched: bool = False
    persistent_write_scope: str = "s3_namespace_only"


@runtime_checkable
class ArtifactStore(Protocol):
    contract_version: str
    profile_id: str

    def write(self, request: ObjectStoreWriteRequest) -> ObjectStoreWriteReceipt: ...

    def read(self, request: ObjectStoreReadRequest) -> ObjectStoreReadReceipt: ...


@runtime_checkable
class RetainedArtifactStore(ArtifactStore, Protocol):
    def rollback(self, request: ObjectStoreRollbackRequest) -> ObjectStoreRollbackReceipt: ...


def build_local_object_store_profile(
    *,
    profile_id: str,
    base_path: str,
    authorization_ref: str,
    max_storage_mb: float = 50.0,
) -> ObjectStoreProfile:
    resolved_base_path = Path(base_path).expanduser().resolve(strict=False)
    return ObjectStoreProfile(
        profile_id=profile_id,
        backend=ObjectStoreBackend.LOCAL_FILE,
        base_uri=f"file://{resolved_base_path}",
        authorization_ref=authorization_ref,
        max_storage_mb=max_storage_mb,
    )


def build_s3_object_store_profile(
    *,
    profile_id: str,
    base_uri: str,
    endpoint_url: str | None,
    region_name: str,
    authorization_ref: str,
    target_environment: str,
    access_key_secret_ref: SecretRef,
    secret_key_secret_ref: SecretRef,
    session_token_secret_ref: SecretRef | None = None,
    shared_infrastructure_allowed: bool = False,
    verify_tls: bool = True,
    addressing_style: str = "path",
    connect_timeout_seconds: int = 10,
    read_timeout_seconds: int = 30,
    max_storage_mb: float = 50.0,
) -> ObjectStoreProfile:
    return ObjectStoreProfile(
        profile_id=profile_id,
        backend=ObjectStoreBackend.S3,
        base_uri=base_uri,
        authorization_ref=authorization_ref,
        target_environment=target_environment,
        local_only=False,
        shared_infrastructure_allowed=shared_infrastructure_allowed,
        persistent_write_scope="s3_namespace_only",
        requested_side_effect_level=SideEffectLevel.P4,
        max_storage_mb=max_storage_mb,
        endpoint_url=endpoint_url,
        region_name=region_name,
        access_key_secret_ref=access_key_secret_ref,
        secret_key_secret_ref=secret_key_secret_ref,
        session_token_secret_ref=session_token_secret_ref,
        verify_tls=verify_tls,
        addressing_style=addressing_style,
        connect_timeout_seconds=connect_timeout_seconds,
        read_timeout_seconds=read_timeout_seconds,
        object_lock_required=True,
        versioning_required=True,
        retention_mode=ObjectStoreRetentionMode.GOVERNANCE,
    )


def evaluate_object_store_write_admission(
    request: ObjectStoreWriteRequest,
    *,
    adapter_profile: ObjectStoreProfile,
) -> ObjectStoreWriteAdmission:
    digest = sha256(request.content).hexdigest()
    blockers = _object_write_blockers(request, adapter_profile=adapter_profile)
    authorization = evaluate_authorization_ticket_for_side_effect(
        request.authorization_ticket,
        action="object_store.write",
        target_environment=adapter_profile.target_environment,
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=[
            adapter_profile.authorization_ref,
            request.producer_ref,
            *([request.producing_run_id] if request.producing_run_id else []),
        ],
        runner_profile_ref=adapter_profile.profile_id,
        command=request.authorization_command,
        requested_resources={"storage_bytes": len(request.content)},
    )
    blockers.extend(authorization.gate.blockers)
    unique_blockers = tuple(dict.fromkeys(blockers))
    return ObjectStoreWriteAdmission(
        allowed=authorization.gate.status == GateStatus.PASS and not unique_blockers,
        content_sha256=digest,
        authorization_gate=authorization.gate,
        authorization_receipt_ref=authorization.receipt.ref(),
        authorization_receipt=authorization.receipt,
        blockers=unique_blockers,
    )


def build_denied_object_store_write_receipt(
    request: ObjectStoreWriteRequest,
    admission: ObjectStoreWriteAdmission,
) -> ObjectStoreWriteReceipt:
    gate = admission.authorization_gate
    if gate.status == GateStatus.PASS:
        gate = GateResult(
            gate_id="core.object_store.write",
            status=GateStatus.FAIL,
            severity=Severity.HIGH,
            message="Object store write denied.",
            evidence_refs=[admission.authorization_receipt_ref.ref_id],
            blockers=list(admission.blockers),
            recommendations=["Use the authorized local adapter profile and an allowed namespace."],
        )
    else:
        gate = gate.model_copy(update={"blockers": list(admission.blockers)})
    return ObjectStoreWriteReceipt(
        status=ObjectStoreWriteStatus.DENIED,
        profile_id=request.profile.profile_id,
        namespace_id=request.namespace_policy.namespace_id,
        object_key=request.object_key,
        content_sha256=admission.content_sha256,
        byte_size=len(request.content),
        producer_ref=request.producer_ref,
        authorization_gate=gate,
        authorization_receipt_ref=admission.authorization_receipt_ref,
        blockers=admission.blockers,
        persistent_write_scope=request.profile.persistent_write_scope,
    )


def _object_write_blockers(
    request: ObjectStoreWriteRequest,
    *,
    adapter_profile: ObjectStoreProfile,
) -> list[str]:
    blockers: list[str] = []
    policy = request.namespace_policy
    key = request.object_key
    if request.profile != adapter_profile:
        blockers.append("adapter_profile_mismatch")
    if adapter_profile.storage_plane != StoragePlane.S3:
        blockers.append("wrong_storage_plane")
    if adapter_profile.backend == ObjectStoreBackend.LOCAL_FILE:
        if adapter_profile.shared_infrastructure_allowed:
            blockers.append("shared_infrastructure_write_blocked")
        if adapter_profile.persistent_write_scope != "local_object_store_only":
            blockers.append("persistent_write_scope_not_local")
    elif adapter_profile.backend == ObjectStoreBackend.S3:
        if adapter_profile.persistent_write_scope != "s3_namespace_only":
            blockers.append("persistent_write_scope_not_s3_namespace")
        if request.retain_until is None:
            blockers.append("s3_retention_until_required")
        if request.authorization_command is None:
            blockers.append("s3_authorization_command_required")
        ticket = request.authorization_ticket
        if (
            ticket is not None
            and ticket.authorization_ticket_id != adapter_profile.authorization_ref
        ):
            blockers.append("authorization_ticket_profile_ref_mismatch")
    profile_max_bytes = int(adapter_profile.max_storage_mb * 1024 * 1024)
    if len(request.content) > profile_max_bytes:
        blockers.append("object_size_exceeds_profile_budget")
    if len(request.content) > policy.max_object_bytes:
        blockers.append("object_size_exceeds_namespace_policy")
    if not policy.content_addressed_required:
        blockers.append("content_addressing_required")
    if policy.overwrite_allowed:
        blockers.append("immutable_object_overwrite_must_be_disabled")
    if key.startswith("/") or "\\" in key or _has_unsafe_path_parts(key):
        blockers.append("unsafe_object_key")
    if not any(key.startswith(prefix) for prefix in policy.allowed_prefixes):
        blockers.append("object_key_prefix_not_allowed")
    if any(key.startswith(prefix) for prefix in policy.denied_prefixes):
        blockers.append("object_key_prefix_denied")
    return blockers


def _validated_sha256(value: str) -> str:
    lowered = value.lower()
    if len(lowered) != 64 or any(char not in "0123456789abcdef" for char in lowered):
        raise ValueError("sha256 must be 64 hexadecimal characters")
    return lowered


def _has_unsafe_path_parts(path: str) -> bool:
    return any(part in {"", ".", ".."} for part in PurePosixPath(path).parts)
