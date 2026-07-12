from __future__ import annotations

from enum import StrEnum
from hashlib import sha256
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.authorization import (
    AuthorizationTicketModel,
    SideEffectLevel,
    validate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    GateResult,
    GateStatus,
    Severity,
)
from chem_compute_core.lifecycle_events import StoragePlane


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
            if self.shared_infrastructure_allowed:
                raise ValueError("local object store cannot allow shared infrastructure")
            if not self.local_only:
                raise ValueError("local object store profiles must be local_only")
            if self.persistent_write_scope != "local_object_store_only":
                raise ValueError(
                    "local object store profiles must use local_object_store_only scope"
                )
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
    producing_run_id: str | None = None
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)


class ObjectStoreWriteReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: ObjectStoreWriteStatus
    profile_id: str = Field(min_length=1)
    namespace_id: str = Field(min_length=1)
    object_key: str = Field(min_length=1)
    object_uri: str | None = None
    content_sha256: str = Field(min_length=64, max_length=64)
    byte_size: int = Field(ge=0)
    artifact_receipt: ArtifactReceipt | None = None
    authorization_gate: GateResult
    blockers: tuple[str, ...] = ()
    shared_infrastructure_touched: bool = False
    persistent_write_scope: str = "local_object_store_only"


def build_local_object_store_profile(
    *,
    profile_id: str,
    base_path: str,
    authorization_ref: str,
    max_storage_mb: float = 50.0,
) -> ObjectStoreProfile:
    return ObjectStoreProfile(
        profile_id=profile_id,
        backend=ObjectStoreBackend.LOCAL_FILE,
        base_uri=f"file://{base_path}",
        authorization_ref=authorization_ref,
        max_storage_mb=max_storage_mb,
    )


def write_local_object_store_bytes(
    request: ObjectStoreWriteRequest,
) -> ObjectStoreWriteReceipt:
    digest = sha256(request.content).hexdigest()
    blockers = _object_write_blockers(request)
    authorization_gate = validate_authorization_ticket_for_side_effect(
        request.authorization_ticket,
        action="object_store.write",
        target_environment="local",
        operator=request.operator,
        purpose=request.purpose,
        runner_profile_ref=request.profile.profile_id,
        requested_resources={"storage_bytes": len(request.content)},
    )
    blockers.extend(authorization_gate.blockers)

    if blockers:
        return _denied_receipt(request, digest, blockers, authorization_gate)

    destination = _local_destination_path(request, digest)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists() or destination.read_bytes() != request.content:
        destination.write_bytes(request.content)

    object_uri = f"file://{destination}"
    return ObjectStoreWriteReceipt(
        status=ObjectStoreWriteStatus.STORED,
        profile_id=request.profile.profile_id,
        namespace_id=request.namespace_policy.namespace_id,
        object_key=request.object_key,
        object_uri=object_uri,
        content_sha256=digest,
        byte_size=len(request.content),
        artifact_receipt=ArtifactReceipt(
            artifact_id=f"artifact.sha256.{digest}",
            uri=object_uri,
            sha256=digest,
            byte_size=len(request.content),
            media_type=request.media_type,
            role=request.role,
            producing_run_id=request.producing_run_id,
        ),
        authorization_gate=authorization_gate,
    )


def _object_write_blockers(request: ObjectStoreWriteRequest) -> list[str]:
    blockers: list[str] = []
    policy = request.namespace_policy
    key = request.object_key
    if request.profile.backend != ObjectStoreBackend.LOCAL_FILE:
        blockers.append("s3_adapter_not_implemented")
    if request.profile.shared_infrastructure_allowed:
        blockers.append("shared_infrastructure_write_blocked")
    if request.profile.storage_plane != StoragePlane.S3:
        blockers.append("wrong_storage_plane")
    if request.profile.persistent_write_scope != "local_object_store_only":
        blockers.append("persistent_write_scope_not_local")
    if len(request.content) > policy.max_object_bytes:
        blockers.append("object_size_exceeds_namespace_policy")
    if key.startswith("/") or "\\" in key or _has_unsafe_path_parts(key):
        blockers.append("unsafe_object_key")
    if not any(key.startswith(prefix) for prefix in policy.allowed_prefixes):
        blockers.append("object_key_prefix_not_allowed")
    if any(key.startswith(prefix) for prefix in policy.denied_prefixes):
        blockers.append("object_key_prefix_denied")
    return blockers


def _denied_receipt(
    request: ObjectStoreWriteRequest,
    digest: str,
    blockers: list[str],
    authorization_gate: GateResult,
) -> ObjectStoreWriteReceipt:
    if authorization_gate.status == GateStatus.PASS:
        gate = GateResult(
            gate_id="core.object_store.write",
            status=GateStatus.FAIL,
            severity=Severity.HIGH,
            message="Object store write denied.",
            evidence_refs=authorization_gate.evidence_refs,
            blockers=blockers,
            recommendations=["Use an authorized local object store profile and namespace."],
        )
    else:
        gate = authorization_gate.model_copy(update={"blockers": blockers})
    return ObjectStoreWriteReceipt(
        status=ObjectStoreWriteStatus.DENIED,
        profile_id=request.profile.profile_id,
        namespace_id=request.namespace_policy.namespace_id,
        object_key=request.object_key,
        content_sha256=digest,
        byte_size=len(request.content),
        authorization_gate=gate,
        blockers=tuple(blockers),
        persistent_write_scope=request.profile.persistent_write_scope,
    )


def _local_destination_path(request: ObjectStoreWriteRequest, digest: str) -> Path:
    base_path = Path(request.profile.base_uri.removeprefix("file://"))
    key_parts = PurePosixPath(request.object_key).parts
    return (
        base_path
        / request.namespace_policy.namespace_id
        / "sha256"
        / digest[:2]
        / digest
        / Path(*key_parts)
    )


def _has_unsafe_path_parts(path: str) -> bool:
    return any(part in {"", ".", ".."} for part in PurePosixPath(path).parts)
