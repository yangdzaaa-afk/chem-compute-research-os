from __future__ import annotations

import base64
import ctypes
import json
import os
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Literal, Protocol, runtime_checkable

from chem_compute_core.contracts import ArtifactRole
from chem_compute_core.evidence_resolution import canonical_model_bytes
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from chem_compute_core import (
    ArtifactStoreIntegrityError,
    ArtifactStoreNotFoundError,
    AuthorizationTicketModel,
    DomainRef,
    EvidenceInvalidError,
    EvidenceNotFoundError,
    EvidenceUntrustedError,
    MetadataStoreMigration,
    MetadataStoreProfile,
    MetadataStoreRecord,
    MetadataStoreTransactionRequest,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    ObjectStoreReadRequest,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    ResolvedEvidenceEnvelope,
    ReviewerAttestation,
    ReviewerAuthorityResolutionReceipt,
    ReviewerAuthoritySnapshot,
    SideEffectLevel,
    StructureReviewAuthorityResolutionReceipt,
    StructureReviewAuthoritySnapshot,
    StructureReviewRequest,
    TypedStorageReadReceipt,
)
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.local_metadata_store import (
    apply_local_metadata_migrations,
    read_local_metadata_record,
    write_local_metadata_records,
)
from chem_compute_ops.openai_structure_reviewer import ResolvedReviewImage

_IDENTITY_SCHEMA_VERSION = "chem_compute_ops.ed25519_identity.v1"
_SIGNATURE_SCHEMA_VERSION = "chem_compute_ops.structure_review_signature.v1"
_INDEX_SCHEMA_VERSION = "chem_compute_ops.structure_review_object_index.v1"
_EVIDENCE_SCHEMA_VERSION = "1.0.0"
_RECORD_TYPE = "structure_review_object_index"
_PERMANENT = "permanent"
_ONE_YEAR = "one_year"
_RETENTION_CLASSES = {_PERMANENT, _ONE_YEAR}


class StructureReviewStoreError(RuntimeError):
    """Fail-closed boundary for signed structure-review persistence."""


@runtime_checkable
class PrivateKeyProtector(Protocol):
    def protect(self, plaintext: bytes) -> bytes: ...

    def unprotect(self, protected: bytes) -> bytes: ...


class _DataBlob(ctypes.Structure):
    _fields_ = (("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_ubyte)))


class WindowsDpapiProtector:
    """Protect private-key bytes with Windows DPAPI CurrentUser scope."""

    _CRYPTPROTECT_UI_FORBIDDEN = 0x1

    def __init__(self, *, description: str = "Chem Compute structure review identity") -> None:
        if os.name != "nt":
            raise OSError("Windows DPAPI is available only on Windows")
        self._description = description
        self._crypt32 = ctypes.WinDLL("Crypt32.dll", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("Kernel32.dll", use_last_error=True)

    def protect(self, plaintext: bytes) -> bytes:
        return self._transform(plaintext, protect=True)

    def unprotect(self, protected: bytes) -> bytes:
        return self._transform(protected, protect=False)

    def _transform(self, content: bytes, *, protect: bool) -> bytes:
        if not content:
            raise ValueError("DPAPI content must not be empty")
        source_buffer = ctypes.create_string_buffer(content, len(content))
        source = _DataBlob(
            len(content),
            ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_ubyte)),
        )
        result = _DataBlob()
        if protect:
            succeeded = self._crypt32.CryptProtectData(
                ctypes.byref(source),
                self._description,
                None,
                None,
                None,
                self._CRYPTPROTECT_UI_FORBIDDEN,
                ctypes.byref(result),
            )
        else:
            succeeded = self._crypt32.CryptUnprotectData(
                ctypes.byref(source),
                None,
                None,
                None,
                None,
                self._CRYPTPROTECT_UI_FORBIDDEN,
                ctypes.byref(result),
            )
        if not succeeded:
            raise OSError(ctypes.get_last_error(), "Windows DPAPI operation failed")
        try:
            return ctypes.string_at(result.pbData, result.cbData)
        finally:
            self._kernel32.LocalFree(result.pbData)


class _IdentityRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[_IDENTITY_SCHEMA_VERSION] = _IDENTITY_SCHEMA_VERSION
    key_id: str = Field(min_length=1)
    authority_ref: DomainRef
    public_key_b64: str = Field(min_length=1)
    public_key_sha256: str
    protected_private_key_b64: str = Field(min_length=1)
    protection_scope: Literal["windows-dpapi-current-user"] = "windows-dpapi-current-user"
    created_at: datetime
    record_sha256: str

    @field_validator("public_key_sha256", "record_sha256")
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _require_sha256(value, "identity digest")

    @model_validator(mode="after")
    def validate_identity(self) -> _IdentityRecord:
        public_key = _decode_b64(self.public_key_b64, "identity public key")
        if len(public_key) != 32:
            raise ValueError("Ed25519 public key must contain 32 bytes")
        public_digest = sha256(public_key).hexdigest()
        expected_key_id = f"ed25519.{public_digest}"
        if self.public_key_sha256 != public_digest or self.key_id != expected_key_id:
            raise ValueError("identity public-key binding mismatch")
        if self.authority_ref != DomainRef(
            ref_id=f"structure-review-signing.{expected_key_id}",
            ref_type="authority",
        ):
            raise ValueError("identity authority binding mismatch")
        _decode_b64(self.protected_private_key_b64, "protected private key")
        expected = _json_sha256(self.model_dump(mode="json", exclude={"record_sha256"}))
        if self.record_sha256 != expected:
            raise ValueError("identity record hash mismatch")
        return self


class Ed25519SigningIdentity:
    def __init__(self, record: _IdentityRecord, private_key: Ed25519PrivateKey) -> None:
        public_bytes = private_key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        if sha256(public_bytes).hexdigest() != record.public_key_sha256:
            raise EvidenceUntrustedError("protected identity private/public key mismatch")
        self._record = record
        self._private_key = private_key

    @classmethod
    def create(
        cls,
        path: Path,
        *,
        protector: PrivateKeyProtector,
        clock: Callable[[], datetime],
    ) -> Ed25519SigningIdentity:
        path = path.resolve(strict=False)
        if path.exists():
            raise FileExistsError(f"signing identity already exists: {path}")
        private_key = Ed25519PrivateKey.generate()
        private_bytes = private_key.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        public_bytes = private_key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        public_digest = sha256(public_bytes).hexdigest()
        key_id = f"ed25519.{public_digest}"
        values = {
            "key_id": key_id,
            "authority_ref": DomainRef(
                ref_id=f"structure-review-signing.{key_id}",
                ref_type="authority",
            ),
            "public_key_b64": base64.b64encode(public_bytes).decode("ascii"),
            "public_key_sha256": public_digest,
            "protected_private_key_b64": base64.b64encode(protector.protect(private_bytes)).decode(
                "ascii"
            ),
            "created_at": _utc(clock()),
        }
        record = _IdentityRecord(
            **values,
            record_sha256=_json_sha256(
                {
                    "schema_version": _IDENTITY_SCHEMA_VERSION,
                    **_jsonable(values),
                    "protection_scope": "windows-dpapi-current-user",
                }
            ),
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        data = _canonical_json_bytes(record.model_dump(mode="json")) + b"\n"
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return cls(record, private_key)

    @classmethod
    def load(
        cls,
        path: Path,
        *,
        protector: PrivateKeyProtector,
    ) -> Ed25519SigningIdentity:
        try:
            record = _IdentityRecord.model_validate_json(path.read_bytes())
            protected = _decode_b64(
                record.protected_private_key_b64,
                "protected private key",
            )
            private_bytes = protector.unprotect(protected)
            private_key = Ed25519PrivateKey.from_private_bytes(private_bytes)
        except (OSError, ValidationError, ValueError) as exc:
            raise EvidenceUntrustedError("signing identity could not be loaded") from exc
        return cls(record, private_key)

    @property
    def key_id(self) -> str:
        return self._record.key_id

    @property
    def authority_ref(self) -> DomainRef:
        return self._record.authority_ref

    @property
    def public_key_sha256(self) -> str:
        return self._record.public_key_sha256

    @property
    def identity_record_sha256(self) -> str:
        return self._record.record_sha256

    def sign(self, payload: bytes) -> str:
        if not payload:
            raise ValueError("signed payload must not be empty")
        return base64.b64encode(self._private_key.sign(payload)).decode("ascii")

    def verify(self, payload: bytes, signature_b64: str) -> bool:
        try:
            signature = _decode_b64(signature_b64, "Ed25519 signature")
            public_key = Ed25519PublicKey.from_public_bytes(
                _decode_b64(self._record.public_key_b64, "identity public key")
            )
            public_key.verify(signature, payload)
        except (InvalidSignature, ValueError):
            return False
        return True


class StructureReviewRetentionPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    raw_and_image_days: int = Field(default=365, ge=1)


class StructureReviewAuthorityPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    policy_id: str = Field(min_length=1)
    issuer_authority_ref: DomainRef
    task_graph_ref: DomainRef
    modeling_decision_ref: DomainRef
    parent_registry_ref: DomainRef
    profile_registry_ref: DomainRef
    task_family: str = Field(min_length=1)
    task_intent: str = Field(min_length=1)
    parent_structure_ref: DomainRef | None = None
    atom_roles: tuple[tuple[str, tuple[int, ...]], ...] = ()
    engine_rule_profile_ref: DomainRef
    render_profile_by_backend: tuple[tuple[str, DomainRef], ...] = Field(min_length=1)
    review_policy_ref: DomainRef
    agent_profile_by_role: tuple[tuple[str, DomainRef], ...] = Field(min_length=1)
    required_backend_ids: tuple[str, ...] = Field(min_length=1)
    required_view_ids: tuple[str, ...] = Field(min_length=1)
    required_reviewer_roster: tuple[str, ...] = Field(min_length=1)
    expected_hashes: tuple[tuple[str, str], ...] = ()
    allow_warnings: bool = False
    consumer_resolver_profile_ref: DomainRef
    consumer_issuer_authority_ref: DomainRef

    @model_validator(mode="after")
    def validate_policy(self) -> StructureReviewAuthorityPolicy:
        if set(dict(self.render_profile_by_backend)) != set(self.required_backend_ids):
            raise ValueError("authority policy backend profile roster mismatch")
        if set(dict(self.agent_profile_by_role)) != set(self.required_reviewer_roster):
            raise ValueError("authority policy reviewer profile roster mismatch")
        if self.consumer_issuer_authority_ref != self.issuer_authority_ref:
            raise ValueError("authority policy issuer mismatch")
        if len(dict(self.expected_hashes)) != len(self.expected_hashes):
            raise ValueError("authority policy expected hashes must be unique")
        for _, digest in self.expected_hashes:
            _require_sha256(digest, "authority policy expected hash")
        return self


class ReviewerAuthorityPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    policy_id: str = Field(min_length=1)
    issuer_authority_ref: DomainRef
    agent_profile_by_role: tuple[tuple[str, DomainRef], ...] = Field(min_length=1)
    model_id: str = Field(min_length=1)
    provider_id: str = Field(min_length=1)
    output_schema_version: str = Field(min_length=1)
    valid_from: datetime
    valid_until: datetime
    revoked_roles: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_policy(self) -> ReviewerAuthorityPolicy:
        profiles = dict(self.agent_profile_by_role)
        if len(profiles) != len(self.agent_profile_by_role):
            raise ValueError("reviewer authority roles must be unique")
        if not set(self.revoked_roles).issubset(profiles):
            raise ValueError("reviewer authority revocation references an unknown role")
        if _utc(self.valid_until) < _utc(self.valid_from):
            raise ValueError("reviewer authority policy window is invalid")
        return self


class SignedStructureReviewObject(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    signature_schema_version: Literal[_SIGNATURE_SCHEMA_VERSION] = _SIGNATURE_SCHEMA_VERSION
    signature_id: str = Field(min_length=1)
    key_id: str = Field(min_length=1)
    issuer_authority_ref: DomainRef
    object_ref: DomainRef
    object_type: str = Field(min_length=1)
    schema_id: str = Field(min_length=1)
    schema_version: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    content_sha256: str
    object_key: str = Field(min_length=1)
    object_manifest_sha256: str
    media_type: str = Field(min_length=1)
    retention_class: Literal["permanent", "one_year"]
    retain_until: datetime | None = None
    producer_ref: str = Field(min_length=1)
    issued_at: datetime
    signature_b64: str = Field(min_length=1)

    @classmethod
    def issue(
        cls,
        *,
        identity: Ed25519SigningIdentity,
        **values: object,
    ) -> SignedStructureReviewObject:
        unsigned = {
            "signature_schema_version": _SIGNATURE_SCHEMA_VERSION,
            "key_id": identity.key_id,
            "issuer_authority_ref": identity.authority_ref,
            **values,
        }
        digest = _json_sha256(_jsonable(unsigned))
        return cls(
            **unsigned,
            signature_id=f"structure-review-signature.{digest}",
            signature_b64=identity.sign(_canonical_json_bytes(_jsonable(unsigned))),
        )

    @field_validator("content_sha256", "object_manifest_sha256")
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _require_sha256(value, "signed object digest")

    @model_validator(mode="after")
    def validate_signature_metadata(self) -> SignedStructureReviewObject:
        if self.object_ref.ref_type != self.object_type:
            raise ValueError("signed object type mismatch")
        if self.retention_class == _PERMANENT and self.retain_until is not None:
            raise ValueError("permanent evidence must not have an expiry date")
        if self.retention_class == _ONE_YEAR and self.retain_until is None:
            raise ValueError("one-year evidence requires a retention date")
        unsigned = self.model_dump(
            mode="json",
            exclude={"signature_id", "signature_b64"},
        )
        expected = _json_sha256(unsigned)
        if self.signature_id != f"structure-review-signature.{expected}":
            raise ValueError("signed object identity mismatch")
        _decode_b64(self.signature_b64, "Ed25519 signature")
        return self

    def signing_bytes(self) -> bytes:
        return _canonical_json_bytes(
            self.model_dump(
                mode="json",
                exclude={"signature_id", "signature_b64"},
            )
        )


class _StoredObjectIndex(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    index_schema_version: Literal[_INDEX_SCHEMA_VERSION] = _INDEX_SCHEMA_VERSION
    object_ref: DomainRef
    object_type: str
    content_sha256: str
    object_key: str
    object_manifest_sha256: str
    signature_object_key: str
    signature_content_sha256: str
    signature_manifest_sha256: str
    key_id: str
    issuer_authority_ref: DomainRef

    @field_validator(
        "content_sha256",
        "object_manifest_sha256",
        "signature_content_sha256",
        "signature_manifest_sha256",
    )
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _require_sha256(value, "stored object digest")


class SignedStructureReviewStore:
    def __init__(
        self,
        *,
        artifact_store: LocalArtifactStoreAdapter,
        object_store_profile: ObjectStoreProfile,
        namespace_policy: ObjectStoreNamespacePolicy,
        metadata_profile: MetadataStoreProfile,
        authorization_ticket: AuthorizationTicketModel,
        identity: Ed25519SigningIdentity,
        model_types: Mapping[str, type[BaseModel]],
        clock: Callable[[], datetime],
        operator: str,
        purpose: str,
        retention_policy: StructureReviewRetentionPolicy,
        freshness_days: int = 30,
    ) -> None:
        if artifact_store.profile_id != object_store_profile.profile_id:
            raise ValueError("structure-review artifact profile mismatch")
        if freshness_days < 1:
            raise ValueError("evidence freshness must be positive")
        if authorization_ticket.side_effect_level != SideEffectLevel.P3:
            raise ValueError("structure-review local persistence requires a P3 ticket")
        self.artifact_store = artifact_store
        self.object_store_profile = object_store_profile
        self.namespace_policy = namespace_policy
        self.metadata_profile = metadata_profile
        self.authorization_ticket = authorization_ticket
        self.identity = identity
        self.model_types = dict(model_types)
        self.clock = clock
        self.operator = operator
        self.purpose = purpose
        self.retention_policy = retention_policy
        self.freshness_days = freshness_days
        self.resolver_profile_ref = DomainRef(
            ref_id=f"structure-review-resolver.{identity.key_id}",
            ref_type="resolver",
        )

    def initialize(self) -> None:
        receipt = apply_local_metadata_migrations(
            self.metadata_profile,
            (_metadata_records_migration(),),
        )
        if receipt.status != "applied":
            raise StructureReviewStoreError(
                f"structure-review metadata migration failed: {receipt.failure_class}"
            )

    def write(
        self,
        *,
        content: BaseModel,
        object_type: str,
        schema_id: str,
        schema_version: str,
        revision: str,
    ) -> DomainRef:
        model_type = self._model_type(object_type)
        try:
            checked = model_type.model_validate(content.model_dump(mode="python"))
        except (AttributeError, TypeError, ValidationError, ValueError) as exc:
            raise EvidenceInvalidError("typed structure-review evidence is invalid") from exc
        payload = canonical_model_bytes(checked)
        digest = sha256(payload).hexdigest()
        object_ref = DomainRef(
            ref_id=f"structure-review-evidence.{object_type}.{digest}",
            ref_type=object_type,
        )
        return self._write_bytes(
            content=payload,
            object_ref=object_ref,
            object_type=object_type,
            schema_id=schema_id,
            schema_version=schema_version,
            revision=revision,
            media_type="application/json",
            retention_class=_PERMANENT,
            producer_ref=object_ref.ref_id,
            role=ArtifactRole.EVIDENCE_PACKET,
        )

    def write_artifact(
        self,
        *,
        content: bytes,
        object_type: str,
        media_type: str,
        retention_class: str,
        producer_ref: str,
        logical_ref: DomainRef | None = None,
    ) -> DomainRef:
        if not content:
            raise EvidenceInvalidError("structure-review artifact must not be empty")
        if retention_class not in _RETENTION_CLASSES:
            raise ValueError("unsupported structure-review retention class")
        if "potcar" in f"{object_type}:{producer_ref}:{logical_ref}".lower():
            raise EvidenceInvalidError("POTCAR-class bytes are forbidden in structure review")
        digest = sha256(content).hexdigest()
        object_ref = logical_ref or DomainRef(
            ref_id=f"structure-review-artifact.{object_type}.{digest}",
            ref_type=object_type,
        )
        role = ArtifactRole.RENDERED_INPUT if media_type == "image/png" else ArtifactRole.INPUT
        return self._write_bytes(
            content=content,
            object_ref=object_ref,
            object_type=object_ref.ref_type,
            schema_id=f"schema.{object_type}",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
            media_type=media_type,
            retention_class=retention_class,
            producer_ref=producer_ref,
            role=role,
        )

    def resolve(
        self,
        ref: DomainRef,
        expected_type: str,
        expected_version: str,
    ) -> ResolvedEvidenceEnvelope[BaseModel]:
        signed, content, _ = self._load_and_verify(ref)
        if signed.object_type != expected_type or signed.schema_version != expected_version:
            raise EvidenceInvalidError("structure-review evidence type or version mismatch")
        model_type = self._model_type(expected_type)
        try:
            model = model_type.model_validate_json(content)
        except (ValidationError, ValueError) as exc:
            raise EvidenceInvalidError("stored typed evidence failed schema validation") from exc
        if canonical_model_bytes(model) != content:
            raise EvidenceInvalidError("stored typed evidence is not canonical")
        now = _utc(self.clock())
        fresh_until = now + timedelta(days=self.freshness_days)
        read_receipt = TypedStorageReadReceipt.issue(
            storage_profile_ref=DomainRef(
                ref_id=self.object_store_profile.profile_id,
                ref_type="storage_profile",
            ),
            resolver_profile_ref=self.resolver_profile_ref,
            object_ref=ref,
            object_type=expected_type,
            schema_id=signed.schema_id,
            schema_version=signed.schema_version,
            revision=signed.revision,
            object_sha256=signed.content_sha256,
            manifest_sha256=signed.object_manifest_sha256,
            issuer_authority_ref=self.identity.authority_ref,
            authority_snapshot_sha256=self.identity.identity_record_sha256,
            read_at=now,
            fresh_until=fresh_until,
        )
        return ResolvedEvidenceEnvelope[type(model)].issue(
            object_ref=ref,
            object_type=expected_type,
            schema_id=signed.schema_id,
            schema_version=signed.schema_version,
            revision=signed.revision,
            content=model,
            manifest_sha256=signed.object_manifest_sha256,
            storage_read_receipt=read_receipt,
            resolver_profile_ref=self.resolver_profile_ref,
            issuer_id=self.identity.key_id,
            issuer_authority_ref=self.identity.authority_ref,
            authority_snapshot_sha256=self.identity.identity_record_sha256,
            resolved_at=now,
            fresh_until=fresh_until,
        )

    def resolve_image(self, artifact_ref: DomainRef) -> ResolvedReviewImage:
        signed, content, _ = self._load_and_verify(artifact_ref)
        if signed.media_type != "image/png":
            raise EvidenceInvalidError("resolved review artifact is not a PNG image")
        return ResolvedReviewImage(
            artifact_ref=artifact_ref,
            content=content,
            media_type="image/png",
            content_sha256=signed.content_sha256,
        )

    def inspect(self, ref: DomainRef) -> SignedStructureReviewObject:
        signed, _, _ = self._load_and_verify(ref)
        return signed

    def _write_bytes(
        self,
        *,
        content: bytes,
        object_ref: DomainRef,
        object_type: str,
        schema_id: str,
        schema_version: str,
        revision: str,
        media_type: str,
        retention_class: str,
        producer_ref: str,
        role: ArtifactRole,
    ) -> DomainRef:
        if object_ref.ref_type != object_type:
            raise EvidenceInvalidError("structure-review object ref type mismatch")
        existing = read_local_metadata_record(
            self.metadata_profile,
            _record_id(object_ref),
        )
        if existing is not None:
            signed, existing_content, _ = self._load_and_verify(object_ref)
            # The signed first producer remains provenance; later preparations may
            # safely reuse the same immutable project-level content object.
            expected = (
                content,
                object_type,
                schema_id,
                schema_version,
                revision,
                media_type,
                retention_class,
            )
            actual = (
                existing_content,
                signed.object_type,
                signed.schema_id,
                signed.schema_version,
                signed.revision,
                signed.media_type,
                signed.retention_class,
            )
            if actual != expected:
                raise EvidenceInvalidError("immutable structure-review object metadata mismatch")
            return object_ref
        now = _utc(self.clock())
        retain_until = (
            None
            if retention_class == _PERMANENT
            else now + timedelta(days=self.retention_policy.raw_and_image_days)
        )
        content_sha256 = sha256(content).hexdigest()
        ref_digest = _json_sha256(object_ref.model_dump(mode="json"))
        object_key = f"objects/{ref_digest}.bin"
        object_receipt = self._write_cas(
            object_key=object_key,
            content=content,
            media_type=media_type,
            role=role,
            producer_ref=producer_ref,
            retain_until=retain_until,
        )
        if object_receipt.manifest_sha256 is None:
            raise EvidenceInvalidError("stored structure-review object has no manifest")
        signed = SignedStructureReviewObject.issue(
            identity=self.identity,
            object_ref=object_ref,
            object_type=object_type,
            schema_id=schema_id,
            schema_version=schema_version,
            revision=revision,
            content_sha256=content_sha256,
            object_key=object_key,
            object_manifest_sha256=object_receipt.manifest_sha256,
            media_type=media_type,
            retention_class=retention_class,
            retain_until=retain_until,
            producer_ref=producer_ref,
            issued_at=now,
        )
        signature_content = _canonical_json_bytes(signed.model_dump(mode="json"))
        signature_sha256 = sha256(signature_content).hexdigest()
        signature_key = f"signatures/{signature_sha256}.json"
        signature_receipt = self._write_cas(
            object_key=signature_key,
            content=signature_content,
            media_type="application/vnd.chem-compute.structure-review-signature+json",
            role=ArtifactRole.EVIDENCE_PACKET,
            producer_ref=object_ref.ref_id,
            retain_until=None,
        )
        if signature_receipt.manifest_sha256 is None:
            raise EvidenceInvalidError("stored structure-review signature has no manifest")
        index = _StoredObjectIndex(
            object_ref=object_ref,
            object_type=object_type,
            content_sha256=content_sha256,
            object_key=object_key,
            object_manifest_sha256=object_receipt.manifest_sha256,
            signature_object_key=signature_key,
            signature_content_sha256=signature_sha256,
            signature_manifest_sha256=signature_receipt.manifest_sha256,
            key_id=self.identity.key_id,
            issuer_authority_ref=self.identity.authority_ref,
        )
        metadata_record = MetadataStoreRecord(
            record_id=_record_id(object_ref),
            record_type=_RECORD_TYPE,
            payload=index.model_dump(mode="json"),
            authoritative_refs=(
                self.identity.authority_ref.ref_id,
                self.authorization_ticket.authorization_ticket_id,
            ),
            artifact_receipt_refs=(
                object_receipt.authorization_receipt_ref.ref_id,
                signature_receipt.authorization_receipt_ref.ref_id,
            ),
            idempotency_key=_record_id(object_ref),
        )
        transaction = write_local_metadata_records(
            MetadataStoreTransactionRequest(
                transaction_id=f"structure-review-index.{ref_digest}",
                profile=self.metadata_profile,
                records=(metadata_record,),
            )
        )
        if transaction.status != "committed":
            concurrent = read_local_metadata_record(
                self.metadata_profile,
                metadata_record.record_id,
            )
            if concurrent != metadata_record:
                raise EvidenceInvalidError(
                    f"structure-review metadata write failed: {transaction.failure_class}"
                )
        self._load_and_verify(object_ref)
        return object_ref

    def _write_cas(
        self,
        *,
        object_key: str,
        content: bytes,
        media_type: str,
        role: ArtifactRole,
        producer_ref: str,
        retain_until: datetime | None,
    ):
        receipt = self.artifact_store.write(
            ObjectStoreWriteRequest(
                profile=self.object_store_profile,
                namespace_policy=self.namespace_policy,
                object_key=object_key,
                content=content,
                media_type=media_type,
                role=role,
                producer_ref=producer_ref,
                producing_run_id=None,
                authorization_ticket=self.authorization_ticket,
                operator=self.operator,
                purpose=self.purpose,
                idempotency_key=f"{self.namespace_policy.namespace_id}:{object_key}",
                retain_until=retain_until,
            )
        )
        if receipt.status != ObjectStoreWriteStatus.STORED:
            raise EvidenceUntrustedError(
                "structure-review artifact write was denied: " + ",".join(receipt.blockers)
            )
        return receipt

    def _load_and_verify(
        self,
        ref: DomainRef,
    ) -> tuple[SignedStructureReviewObject, bytes, _StoredObjectIndex]:
        metadata = read_local_metadata_record(self.metadata_profile, _record_id(ref))
        if metadata is None:
            raise EvidenceNotFoundError("structure-review evidence index was not found")
        if metadata.record_type != _RECORD_TYPE:
            raise EvidenceInvalidError("structure-review evidence index type mismatch")
        try:
            index = _StoredObjectIndex.model_validate(metadata.payload)
        except ValidationError as exc:
            raise EvidenceInvalidError("structure-review evidence index is invalid") from exc
        if index.object_ref != ref or index.object_type != ref.ref_type:
            raise EvidenceInvalidError("structure-review evidence index ref mismatch")
        if (
            index.key_id != self.identity.key_id
            or index.issuer_authority_ref != self.identity.authority_ref
        ):
            raise EvidenceUntrustedError("structure-review signing identity mismatch")
        if self.identity.authority_ref.ref_id not in metadata.authoritative_refs:
            raise EvidenceUntrustedError("structure-review metadata authority is missing")
        object_read = self._read_cas(
            object_key=index.object_key,
            content_sha256=index.content_sha256,
            manifest_sha256=index.object_manifest_sha256,
        )
        signature_read = self._read_cas(
            object_key=index.signature_object_key,
            content_sha256=index.signature_content_sha256,
            manifest_sha256=index.signature_manifest_sha256,
        )
        try:
            signed = SignedStructureReviewObject.model_validate_json(signature_read.content)
        except (ValidationError, ValueError) as exc:
            raise EvidenceInvalidError("structure-review signature sidecar is invalid") from exc
        if _canonical_json_bytes(signed.model_dump(mode="json")) != signature_read.content:
            raise EvidenceInvalidError("structure-review signature sidecar is not canonical")
        bindings = (
            (signed.object_ref, index.object_ref),
            (signed.object_type, index.object_type),
            (signed.content_sha256, index.content_sha256),
            (signed.object_key, index.object_key),
            (signed.object_manifest_sha256, index.object_manifest_sha256),
            (signed.key_id, index.key_id),
            (signed.issuer_authority_ref, index.issuer_authority_ref),
        )
        if any(actual != expected for actual, expected in bindings):
            raise EvidenceInvalidError("structure-review signed index binding mismatch")
        if not self.identity.verify(signed.signing_bytes(), signed.signature_b64):
            raise EvidenceUntrustedError("structure-review Ed25519 signature is invalid")
        if sha256(object_read.content).hexdigest() != signed.content_sha256:
            raise EvidenceInvalidError("structure-review content integrity failure")
        return signed, object_read.content, index

    def _read_cas(
        self,
        *,
        object_key: str,
        content_sha256: str,
        manifest_sha256: str,
    ):
        try:
            return self.artifact_store.read(
                ObjectStoreReadRequest(
                    profile=self.object_store_profile,
                    namespace_policy=self.namespace_policy,
                    object_key=object_key,
                    expected_sha256=content_sha256,
                    expected_manifest_sha256=manifest_sha256,
                )
            )
        except ArtifactStoreNotFoundError as exc:
            raise EvidenceNotFoundError("structure-review artifact was not found") from exc
        except ArtifactStoreIntegrityError as exc:
            raise EvidenceInvalidError("structure-review artifact integrity failure") from exc

    def _model_type(self, object_type: str) -> type[BaseModel]:
        try:
            return self.model_types[object_type]
        except KeyError as exc:
            raise EvidenceInvalidError(
                f"unregistered structure-review evidence type: {object_type}"
            ) from exc


class PersistentStructureReviewRequirementResolver:
    def __init__(
        self,
        *,
        policy: StructureReviewAuthorityPolicy,
        store: SignedStructureReviewStore,
        clock: Callable[[], datetime],
    ) -> None:
        if policy.issuer_authority_ref != store.identity.authority_ref:
            raise EvidenceUntrustedError("requirement policy signing authority mismatch")
        self.policy = policy
        self.store = store
        self.clock = clock
        policy_ref = store.write(
            content=policy,
            object_type="structure_review_authority_policy",
            schema_id="schema.structure_review_authority_policy",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
        )
        self.policy_evidence = store.resolve(
            policy_ref,
            "structure_review_authority_policy",
            _EVIDENCE_SCHEMA_VERSION,
        )

    def resolve(
        self,
        request: StructureReviewRequest,
    ) -> ResolvedEvidenceEnvelope[StructureReviewAuthorityResolutionReceipt]:
        checked_request = StructureReviewRequest.model_validate(request.model_dump(mode="python"))
        policy = StructureReviewAuthorityPolicy.model_validate(
            self.policy_evidence.content.model_dump(mode="python")
        )
        expected_hashes = dict(policy.expected_hashes)
        expected_hashes["authority_policy"] = self.policy_evidence.content_sha256
        snapshot = StructureReviewAuthoritySnapshot(
            task_graph_ref=policy.task_graph_ref,
            modeling_decision_ref=policy.modeling_decision_ref,
            parent_registry_ref=policy.parent_registry_ref,
            profile_registry_ref=policy.profile_registry_ref,
            task_family=policy.task_family,
            task_intent=policy.task_intent,
            parent_structure_ref=policy.parent_structure_ref,
            atom_roles=policy.atom_roles,
            engine_rule_profile_ref=policy.engine_rule_profile_ref,
            render_profile_by_backend=policy.render_profile_by_backend,
            review_policy_ref=policy.review_policy_ref,
            agent_profile_by_role=policy.agent_profile_by_role,
            required_backend_ids=policy.required_backend_ids,
            required_view_ids=policy.required_view_ids,
            required_reviewer_roster=policy.required_reviewer_roster,
            expected_hashes=tuple(sorted(expected_hashes.items())),
            allow_warnings=policy.allow_warnings,
            consumer_resolver_profile_ref=policy.consumer_resolver_profile_ref,
            consumer_issuer_authority_ref=policy.consumer_issuer_authority_ref,
        )
        snapshot_ref = self.store.write(
            content=snapshot,
            object_type="structure_review_authority_snapshot",
            schema_id="schema.structure_review_authority_snapshot",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
        )
        snapshot_evidence = self.store.resolve(
            snapshot_ref,
            "structure_review_authority_snapshot",
            _EVIDENCE_SCHEMA_VERSION,
        )
        receipt = StructureReviewAuthorityResolutionReceipt.resolve(
            request=checked_request,
            authority_snapshot_evidence=snapshot_evidence,
            issued_at=_utc(self.clock()),
        )
        receipt_ref = self.store.write(
            content=receipt,
            object_type="structure_review_authority_resolution_receipt",
            schema_id="schema.structure_review_authority_resolution_receipt",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
        )
        return self.store.resolve(
            receipt_ref,
            "structure_review_authority_resolution_receipt",
            _EVIDENCE_SCHEMA_VERSION,
        )


class PersistentReviewerAuthorityResolver:
    def __init__(
        self,
        *,
        policy: ReviewerAuthorityPolicy,
        store: SignedStructureReviewStore,
        clock: Callable[[], datetime],
    ) -> None:
        if policy.issuer_authority_ref != store.identity.authority_ref:
            raise EvidenceUntrustedError("reviewer policy signing authority mismatch")
        self.policy = policy
        self.store = store
        self.clock = clock
        policy_ref = store.write(
            content=policy,
            object_type="reviewer_authority_policy",
            schema_id="schema.reviewer_authority_policy",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
        )
        self.policy_evidence = store.resolve(
            policy_ref,
            "reviewer_authority_policy",
            _EVIDENCE_SCHEMA_VERSION,
        )

    def resolve(
        self,
        attestation: ResolvedEvidenceEnvelope[ReviewerAttestation],
    ) -> ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt]:
        checked = ResolvedEvidenceEnvelope[ReviewerAttestation].model_validate(
            attestation.model_dump(mode="python")
        )
        if (
            checked.issuer_id != self.store.identity.key_id
            or checked.issuer_authority_ref != self.store.identity.authority_ref
        ):
            raise EvidenceUntrustedError("reviewer attestation storage authority mismatch")
        policy = ReviewerAuthorityPolicy.model_validate(
            self.policy_evidence.content.model_dump(mode="python")
        )
        content = checked.content
        expected_profile = dict(policy.agent_profile_by_role).get(content.reviewer_role)
        trusted = (
            content.issuer_authority_ref == policy.issuer_authority_ref
            and expected_profile == content.agent_profile_ref
            and content.model_id == policy.model_id
            and content.provider_id == policy.provider_id
            and content.output_schema_version == policy.output_schema_version
        )
        snapshot = ReviewerAuthoritySnapshot(
            issuer_authority_ref=content.issuer_authority_ref,
            orchestration_run_ref=content.orchestration_run_ref,
            reviewer_role=content.reviewer_role,
            agent_profile_ref=content.agent_profile_ref,
            model_id=content.model_id,
            provider_id=content.provider_id,
            output_schema_version=content.output_schema_version,
            trusted=trusted,
            revoked=content.reviewer_role in policy.revoked_roles,
            valid_from=policy.valid_from,
            valid_until=policy.valid_until,
        )
        snapshot_ref = self.store.write(
            content=snapshot,
            object_type="reviewer_authority_snapshot",
            schema_id="schema.reviewer_authority_snapshot",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
        )
        snapshot_evidence = self.store.resolve(
            snapshot_ref,
            "reviewer_authority_snapshot",
            _EVIDENCE_SCHEMA_VERSION,
        )
        receipt = ReviewerAuthorityResolutionReceipt.resolve(
            attestation_evidence=checked,
            authority_snapshot_evidence=snapshot_evidence,
            issued_at=_utc(self.clock()),
        )
        receipt_ref = self.store.write(
            content=receipt,
            object_type="reviewer_authority_resolution_receipt",
            schema_id="schema.reviewer_authority_resolution_receipt",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
        )
        return self.store.resolve(
            receipt_ref,
            "reviewer_authority_resolution_receipt",
            _EVIDENCE_SCHEMA_VERSION,
        )


def _metadata_records_migration() -> MetadataStoreMigration:
    return MetadataStoreMigration(
        migration_id="structure-review-metadata.0001.records",
        target_version=1,
        apply_sql=(
            """
            create table metadata_records (
                record_id text primary key,
                record_type text not null,
                payload_json text not null,
                authoritative_refs_json text not null,
                artifact_receipt_refs_json text not null,
                idempotency_key text not null unique,
                created_at text not null
            )
            """,
        ),
        rollback_sql=("drop table metadata_records",),
    )


def _record_id(ref: DomainRef) -> str:
    return f"structure-review-object.{_json_sha256(ref.model_dump(mode='json'))}"


def _canonical_json_bytes(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _json_sha256(payload: object) -> str:
    return sha256(_canonical_json_bytes(payload)).hexdigest()


def _jsonable(values: Mapping[str, object]) -> dict[str, object]:
    return {
        key: (
            value.model_dump(mode="json")
            if isinstance(value, BaseModel)
            else _utc(value).isoformat().replace("+00:00", "Z")
            if isinstance(value, datetime)
            else value
        )
        for key, value in values.items()
    }


def _decode_b64(value: str, label: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{label} must be valid base64") from exc


def _require_sha256(value: str, label: str) -> str:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{label} must be lowercase SHA-256")
    return value


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("structure-review timestamps must include a timezone")
    return value.astimezone(UTC)


__all__ = [
    "Ed25519SigningIdentity",
    "PersistentReviewerAuthorityResolver",
    "PersistentStructureReviewRequirementResolver",
    "PrivateKeyProtector",
    "ReviewerAuthorityPolicy",
    "SignedStructureReviewObject",
    "SignedStructureReviewStore",
    "StructureReviewAuthorityPolicy",
    "StructureReviewRetentionPolicy",
    "StructureReviewStoreError",
    "WindowsDpapiProtector",
]
