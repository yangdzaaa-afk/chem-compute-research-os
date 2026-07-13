from __future__ import annotations

from enum import StrEnum
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.authorization import (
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
    Severity,
)
from chem_compute_core.lifecycle_events import StoragePlane

ARTIFACT_STORE_CONTRACT_VERSION = "chem_compute_core.artifact_store.v1"
_ARTIFACT_STORE_CONTRACT_VERSION_PATTERN = (
    "^chem_compute_core\\.artifact_store\\.v1$"
)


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


class ObjectStoreProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile_id: str = Field(min_length=1)
    backend: ObjectStoreBackend
    base_uri: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    storage_plane: StoragePlane = StoragePlane.S3
    local_only: bool = True
    shared_infrastructure_allowed: bool = False
    persistent_write_scope: str = "local_object_store_only"
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P3
    max_storage_mb: float = Field(default=50.0, gt=0)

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
        elif not self.base_uri.startswith("s3://"):
            raise ValueError("s3 object store profiles require s3:// base_uri")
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
    expected_existing_manifest_sha256: str | None = None

    @field_validator("expected_existing_manifest_sha256")
    @classmethod
    def validate_existing_manifest_digest(cls, value: str | None) -> str | None:
        return _validated_sha256(value) if value is not None else None


class ObjectStoreReadRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile: ObjectStoreProfile
    namespace_policy: ObjectStoreNamespacePolicy
    object_key: str = Field(min_length=1)
    expected_sha256: str
    expected_manifest_sha256: str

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

    @field_validator("content_sha256", "manifest_sha256")
    @classmethod
    def validate_read_digest(cls, value: str) -> str:
        return _validated_sha256(value)


@runtime_checkable
class ArtifactStore(Protocol):
    contract_version: str
    profile_id: str

    def write(self, request: ObjectStoreWriteRequest) -> ObjectStoreWriteReceipt: ...

    def read(self, request: ObjectStoreReadRequest) -> ObjectStoreReadReceipt: ...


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
        target_environment="local",
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=[
            adapter_profile.authorization_ref,
            request.producer_ref,
            *([request.producing_run_id] if request.producing_run_id else []),
        ],
        runner_profile_ref=adapter_profile.profile_id,
        requested_resources={"storage_bytes": len(request.content)},
    )
    blockers.extend(authorization.gate.blockers)
    unique_blockers = tuple(dict.fromkeys(blockers))
    return ObjectStoreWriteAdmission(
        allowed=authorization.gate.status == GateStatus.PASS and not unique_blockers,
        content_sha256=digest,
        authorization_gate=authorization.gate,
        authorization_receipt_ref=authorization.receipt.ref(),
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
            recommendations=[
                "Use the authorized local adapter profile and an allowed namespace."
            ],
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
    if adapter_profile.backend != ObjectStoreBackend.LOCAL_FILE:
        blockers.append("local_adapter_requires_local_file_backend")
    if adapter_profile.shared_infrastructure_allowed:
        blockers.append("shared_infrastructure_write_blocked")
    if adapter_profile.storage_plane != StoragePlane.S3:
        blockers.append("wrong_storage_plane")
    if adapter_profile.persistent_write_scope != "local_object_store_only":
        blockers.append("persistent_write_scope_not_local")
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
