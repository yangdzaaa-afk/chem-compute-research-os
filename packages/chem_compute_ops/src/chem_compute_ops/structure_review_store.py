from __future__ import annotations

import base64
import ctypes
import json
import os
import sqlite3
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any, Final, Literal, Protocol, cast, runtime_checkable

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
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    ResolvedEvidenceEnvelope,
    ReviewerAttestation,
    ReviewerAuthorityResolutionReceipt,
    ReviewerAuthoritySnapshot,
    SideEffectLevel,
    StructureReviewAuthorityContext,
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

_IDENTITY_SCHEMA_VERSION: Final = "chem_compute_ops.ed25519_identity.v1"
_SIGNATURE_SCHEMA_VERSION: Final = "chem_compute_ops.structure_review_signature.v1"
_INDEX_SCHEMA_VERSION: Final = "chem_compute_ops.structure_review_object_index.v1"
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
        if sys.platform != "win32":
            raise OSError("Windows DPAPI is available only on Windows")
        self._description = description
        self._crypt32 = ctypes.WinDLL("Crypt32.dll", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("Kernel32.dll", use_last_error=True)

    def protect(self, plaintext: bytes) -> bytes:
        return self._transform(plaintext, protect=True)

    def unprotect(self, protected: bytes) -> bytes:
        return self._transform(protected, protect=False)

    def _transform(self, content: bytes, *, protect: bool) -> bytes:
        if sys.platform != "win32":
            raise OSError("Windows DPAPI is available only on Windows")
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

    schema_version: Literal["chem_compute_ops.ed25519_identity.v1"] = _IDENTITY_SCHEMA_VERSION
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
        values: dict[str, Any] = {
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
    engine_rule_profile_by_review_profile: tuple[tuple[str, DomainRef], ...] = ()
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
        if len(dict(self.engine_rule_profile_by_review_profile)) != len(
            self.engine_rule_profile_by_review_profile
        ):
            raise ValueError("authority policy review-profile rules must be unique")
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

    signature_schema_version: Literal["chem_compute_ops.structure_review_signature.v1"] = (
        _SIGNATURE_SCHEMA_VERSION
    )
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
        unsigned: dict[str, Any] = {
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

    index_schema_version: Literal["chem_compute_ops.structure_review_object_index.v1"] = (
        _INDEX_SCHEMA_VERSION
    )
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
            (
                _metadata_records_migration(),
                _structure_review_lifecycle_index_migration(),
                _neb_qualification_index_migration(),
                _vasp_submission_index_migration(),
            ),
        )
        if receipt.status != "applied":
            raise StructureReviewStoreError(
                f"structure-review metadata migration failed: {receipt.failure_class}"
            )

    def bind_task_context(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
    ) -> None:
        self.inspect(task_context_ref)
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection, connection:
            row = connection.execute(
                """
                select task_context_ref_id, task_context_ref_type
                from structure_review_lifecycle_index
                where task_ref_id = ? and task_ref_type = ?
                """,
                (task_ref.ref_id, task_ref.ref_type),
            ).fetchone()
            if row is None:
                connection.execute(
                    """
                    insert into structure_review_lifecycle_index
                    (
                        task_ref_id,
                        task_ref_type,
                        task_context_ref_id,
                        task_context_ref_type,
                        lifecycle_state_ref_id,
                        lifecycle_state_ref_type,
                        preparation_ref_id,
                        preparation_ref_type,
                        generation,
                        updated_at
                    )
                    values (?, ?, ?, ?, null, null, null, null, 0, ?)
                    """,
                    (
                        task_ref.ref_id,
                        task_ref.ref_type,
                        task_context_ref.ref_id,
                        task_context_ref.ref_type,
                        _utc(self.clock()).isoformat(),
                    ),
                )
                return
            current_context_ref = DomainRef(ref_id=row[0], ref_type=row[1])
            if current_context_ref == task_context_ref:
                return
            connection.execute(
                """
                update structure_review_lifecycle_index
                set
                    task_context_ref_id = ?,
                    task_context_ref_type = ?,
                    lifecycle_state_ref_id = null,
                    lifecycle_state_ref_type = null,
                    preparation_ref_id = null,
                    preparation_ref_type = null,
                    generation = generation + 1,
                    updated_at = ?
                where task_ref_id = ? and task_ref_type = ?
                """,
                (
                    task_context_ref.ref_id,
                    task_context_ref.ref_type,
                    _utc(self.clock()).isoformat(),
                    task_ref.ref_id,
                    task_ref.ref_type,
                ),
            )

    def resolve_task_context_ref(self, task_ref: DomainRef) -> DomainRef:
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection:
            row = connection.execute(
                """
                select task_context_ref_id, task_context_ref_type
                from structure_review_lifecycle_index
                where task_ref_id = ? and task_ref_type = ?
                """,
                (task_ref.ref_id, task_ref.ref_type),
            ).fetchone()
        if row is None:
            raise EvidenceNotFoundError("structure-review task context was not found")
        context_ref = DomainRef(ref_id=row[0], ref_type=row[1])
        self.inspect(context_ref)
        return context_ref

    def bind_neb_qualification_context(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
    ) -> None:
        if task_ref.ref_type != "calculation_task":
            raise ValueError("NEB qualification task ref type mismatch")
        self.inspect(qualification_context_ref)
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection, connection:
            row = connection.execute(
                """
                select qualification_context_ref_id, qualification_context_ref_type
                from structure_review_neb_qualification_index
                where task_ref_id = ? and task_ref_type = ?
                """,
                (task_ref.ref_id, task_ref.ref_type),
            ).fetchone()
            if row is None:
                connection.execute(
                    """
                    insert into structure_review_neb_qualification_index
                    (
                        task_ref_id,
                        task_ref_type,
                        qualification_context_ref_id,
                        qualification_context_ref_type,
                        latest_result_ref_id,
                        latest_result_ref_type,
                        generation,
                        updated_at
                    )
                    values (?, ?, ?, ?, null, null, 0, ?)
                    """,
                    (
                        task_ref.ref_id,
                        task_ref.ref_type,
                        qualification_context_ref.ref_id,
                        qualification_context_ref.ref_type,
                        _utc(self.clock()).isoformat(),
                    ),
                )
                return
            current_context_ref = DomainRef(ref_id=row[0], ref_type=row[1])
            if current_context_ref == qualification_context_ref:
                return
            connection.execute(
                """
                update structure_review_neb_qualification_index
                set
                    qualification_context_ref_id = ?,
                    qualification_context_ref_type = ?,
                    latest_result_ref_id = null,
                    latest_result_ref_type = null,
                    generation = generation + 1,
                    updated_at = ?
                where task_ref_id = ? and task_ref_type = ?
                """,
                (
                    qualification_context_ref.ref_id,
                    qualification_context_ref.ref_type,
                    _utc(self.clock()).isoformat(),
                    task_ref.ref_id,
                    task_ref.ref_type,
                ),
            )

    def resolve_neb_qualification_context_ref(self, task_ref: DomainRef) -> DomainRef:
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection:
            row = connection.execute(
                """
                select qualification_context_ref_id, qualification_context_ref_type
                from structure_review_neb_qualification_index
                where task_ref_id = ? and task_ref_type = ?
                """,
                (task_ref.ref_id, task_ref.ref_type),
            ).fetchone()
        if row is None:
            raise EvidenceNotFoundError("NEB qualification context was not found")
        context_ref = DomainRef(ref_id=row[0], ref_type=row[1])
        self.inspect(context_ref)
        return context_ref

    def read_neb_qualification_result_ref(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
    ) -> DomainRef | None:
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection:
            row = connection.execute(
                """
                select
                    qualification_context_ref_id,
                    qualification_context_ref_type,
                    latest_result_ref_id,
                    latest_result_ref_type
                from structure_review_neb_qualification_index
                where task_ref_id = ? and task_ref_type = ?
                """,
                (task_ref.ref_id, task_ref.ref_type),
            ).fetchone()
        if row is None:
            raise EvidenceNotFoundError("NEB qualification context was not found")
        current_context_ref = DomainRef(ref_id=row[0], ref_type=row[1])
        if current_context_ref != qualification_context_ref:
            raise EvidenceUntrustedError("NEB qualification context changed")
        if row[2] is None:
            return None
        result_ref = DomainRef(ref_id=row[2], ref_type=row[3])
        self.inspect(result_ref)
        return result_ref

    def compare_and_set_neb_qualification_result_ref(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
        expected_result_ref: DomainRef | None,
        new_result_ref: DomainRef,
    ) -> None:
        self.inspect(new_result_ref)
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection:
            connection.execute("begin immediate")
            row = connection.execute(
                """
                select
                    qualification_context_ref_id,
                    qualification_context_ref_type,
                    latest_result_ref_id,
                    latest_result_ref_type
                from structure_review_neb_qualification_index
                where task_ref_id = ? and task_ref_type = ?
                """,
                (task_ref.ref_id, task_ref.ref_type),
            ).fetchone()
            if row is None:
                raise EvidenceNotFoundError("NEB qualification context was not found")
            current_context_ref = DomainRef(ref_id=row[0], ref_type=row[1])
            if current_context_ref != qualification_context_ref:
                raise EvidenceUntrustedError("NEB qualification context changed")
            current_result_ref = (
                DomainRef(ref_id=row[2], ref_type=row[3]) if row[2] is not None else None
            )
            if current_result_ref != expected_result_ref:
                raise EvidenceUntrustedError("NEB qualification result changed")
            connection.execute(
                """
                update structure_review_neb_qualification_index
                set
                    latest_result_ref_id = ?,
                    latest_result_ref_type = ?,
                    generation = generation + 1,
                    updated_at = ?
                where task_ref_id = ? and task_ref_type = ?
                """,
                (
                    new_result_ref.ref_id,
                    new_result_ref.ref_type,
                    _utc(self.clock()).isoformat(),
                    task_ref.ref_id,
                    task_ref.ref_type,
                ),
            )
            connection.commit()

    def bind_vasp_submission(
        self,
        *,
        request_locator: str,
        request_ref: DomainRef,
        resolved_submission_ref: DomainRef,
    ) -> None:
        locator = _canonical_submission_locator(request_locator)
        if resolved_submission_ref.ref_type != "vasp_resolved_submission":
            raise ValueError("VASP resolved submission ref type mismatch")
        self.inspect(resolved_submission_ref)
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection:
            connection.execute("begin immediate")
            row = connection.execute(
                """
                select resolved_submission_ref_id, resolved_submission_ref_type
                from structure_review_vasp_submission_index
                where request_locator = ? and request_ref_id = ? and request_ref_type = ?
                """,
                (locator, request_ref.ref_id, request_ref.ref_type),
            ).fetchone()
            if row is None:
                try:
                    connection.execute(
                        """
                        insert into structure_review_vasp_submission_index
                        (
                            request_locator,
                            request_ref_id,
                            request_ref_type,
                            resolved_submission_ref_id,
                            resolved_submission_ref_type,
                            evidence_ref_id,
                            evidence_ref_type,
                            generation,
                            updated_at
                        )
                        values (?, ?, ?, ?, ?, null, null, 0, ?)
                        """,
                        (
                            locator,
                            request_ref.ref_id,
                            request_ref.ref_type,
                            resolved_submission_ref.ref_id,
                            resolved_submission_ref.ref_type,
                            _utc(self.clock()).isoformat(),
                        ),
                    )
                except sqlite3.IntegrityError as exc:
                    raise EvidenceUntrustedError(
                        "VASP resolved submission is already bound"
                    ) from exc
                connection.commit()
                return
            current_ref = DomainRef(ref_id=row[0], ref_type=row[1])
            if current_ref != resolved_submission_ref:
                raise EvidenceUntrustedError("VASP resolved submission changed")
            connection.commit()

    def resolve_vasp_submission_ref(
        self,
        *,
        request_locator: str,
        request_ref: DomainRef,
    ) -> DomainRef:
        locator = _canonical_submission_locator(request_locator)
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(
            database_path.absolute().as_uri() + "?mode=ro", uri=True
        ) as connection:
            row = connection.execute(
                """
                select resolved_submission_ref_id, resolved_submission_ref_type
                from structure_review_vasp_submission_index
                where request_locator = ? and request_ref_id = ? and request_ref_type = ?
                """,
                (locator, request_ref.ref_id, request_ref.ref_type),
            ).fetchone()
        if row is None:
            raise EvidenceNotFoundError("VASP resolved submission was not found")
        resolved_ref = DomainRef(ref_id=row[0], ref_type=row[1])
        self.inspect(resolved_ref)
        return resolved_ref

    def read_vasp_submission_evidence_ref(
        self,
        *,
        request_locator: str,
        request_ref: DomainRef,
        resolved_submission_ref: DomainRef,
    ) -> DomainRef | None:
        locator = _canonical_submission_locator(request_locator)
        row = self._vasp_submission_index_row(
            locator=locator,
            request_ref=request_ref,
        )
        current_resolved_ref = DomainRef(ref_id=row[0], ref_type=row[1])
        if current_resolved_ref != resolved_submission_ref:
            raise EvidenceUntrustedError("VASP resolved submission changed")
        self.inspect(current_resolved_ref)
        if row[2] is None:
            return None
        evidence_ref = DomainRef(ref_id=row[2], ref_type=cast(str, row[3]))
        self.inspect(evidence_ref)
        return evidence_ref

    def record_vasp_submission_evidence_ref(
        self,
        *,
        request_locator: str,
        request_ref: DomainRef,
        resolved_submission_ref: DomainRef,
        evidence_ref: DomainRef,
    ) -> None:
        locator = _canonical_submission_locator(request_locator)
        if evidence_ref.ref_type != "vasp_submission_evidence":
            raise ValueError("VASP submission evidence ref type mismatch")
        self.inspect(resolved_submission_ref)
        self.inspect(evidence_ref)
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection:
            connection.execute("begin immediate")
            row = connection.execute(
                """
                select
                    resolved_submission_ref_id,
                    resolved_submission_ref_type,
                    evidence_ref_id,
                    evidence_ref_type
                from structure_review_vasp_submission_index
                where request_locator = ? and request_ref_id = ? and request_ref_type = ?
                """,
                (locator, request_ref.ref_id, request_ref.ref_type),
            ).fetchone()
            if row is None:
                raise EvidenceNotFoundError("VASP resolved submission was not found")
            current_resolved_ref = DomainRef(ref_id=row[0], ref_type=row[1])
            if current_resolved_ref != resolved_submission_ref:
                raise EvidenceUntrustedError("VASP resolved submission changed")
            current_evidence_ref = (
                DomainRef(ref_id=row[2], ref_type=row[3]) if row[2] is not None else None
            )
            if current_evidence_ref is not None:
                if current_evidence_ref != evidence_ref:
                    raise EvidenceUntrustedError("VASP submission evidence changed")
                connection.commit()
                return
            connection.execute(
                """
                update structure_review_vasp_submission_index
                set
                    evidence_ref_id = ?,
                    evidence_ref_type = ?,
                    generation = generation + 1,
                    updated_at = ?
                where request_locator = ? and request_ref_id = ? and request_ref_type = ?
                """,
                (
                    evidence_ref.ref_id,
                    evidence_ref.ref_type,
                    _utc(self.clock()).isoformat(),
                    locator,
                    request_ref.ref_id,
                    request_ref.ref_type,
                ),
            )
            connection.commit()

    def _vasp_submission_index_row(
        self,
        *,
        locator: str,
        request_ref: DomainRef,
    ) -> tuple[str, str, str | None, str | None]:
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(
            database_path.absolute().as_uri() + "?mode=ro", uri=True
        ) as connection:
            row = connection.execute(
                """
                select
                    resolved_submission_ref_id,
                    resolved_submission_ref_type,
                    evidence_ref_id,
                    evidence_ref_type
                from structure_review_vasp_submission_index
                where request_locator = ? and request_ref_id = ? and request_ref_type = ?
                """,
                (locator, request_ref.ref_id, request_ref.ref_type),
            ).fetchone()
        if row is None:
            raise EvidenceNotFoundError("VASP resolved submission was not found")
        return cast(tuple[str, str, str | None, str | None], row)

    def read_lifecycle_state_ref(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
    ) -> DomainRef | None:
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection:
            row = connection.execute(
                """
                select
                    task_context_ref_id,
                    task_context_ref_type,
                    lifecycle_state_ref_id,
                    lifecycle_state_ref_type
                from structure_review_lifecycle_index
                where task_ref_id = ? and task_ref_type = ?
                """,
                (task_ref.ref_id, task_ref.ref_type),
            ).fetchone()
        if row is None:
            raise EvidenceNotFoundError("structure-review task context was not found")
        current_context_ref = DomainRef(ref_id=row[0], ref_type=row[1])
        if current_context_ref != task_context_ref:
            raise EvidenceUntrustedError("structure-review task context changed")
        if row[2] is None:
            return None
        state_ref = DomainRef(ref_id=row[2], ref_type=row[3])
        self.inspect(state_ref)
        return state_ref

    def compare_and_set_lifecycle_state_ref(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
        expected_state_ref: DomainRef | None,
        new_state_ref: DomainRef,
        preparation_ref: DomainRef,
    ) -> None:
        self.inspect(new_state_ref)
        if preparation_ref.ref_type != "vasp_structure_review_preparation":
            raise ValueError("structure-review preparation ref type mismatch")
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection:
            connection.execute("begin immediate")
            row = connection.execute(
                """
                select
                    task_context_ref_id,
                    task_context_ref_type,
                    lifecycle_state_ref_id,
                    lifecycle_state_ref_type
                from structure_review_lifecycle_index
                where task_ref_id = ? and task_ref_type = ?
                """,
                (task_ref.ref_id, task_ref.ref_type),
            ).fetchone()
            if row is None:
                raise EvidenceNotFoundError("structure-review task context was not found")
            current_context_ref = DomainRef(ref_id=row[0], ref_type=row[1])
            if current_context_ref != task_context_ref:
                raise EvidenceUntrustedError("structure-review task context changed")
            current_state_ref = (
                DomainRef(ref_id=row[2], ref_type=row[3]) if row[2] is not None else None
            )
            if current_state_ref != expected_state_ref:
                raise EvidenceUntrustedError("structure-review lifecycle state changed")
            connection.execute(
                """
                update structure_review_lifecycle_index
                set
                    lifecycle_state_ref_id = ?,
                    lifecycle_state_ref_type = ?,
                    preparation_ref_id = ?,
                    preparation_ref_type = ?,
                    generation = generation + 1,
                    updated_at = ?
                where task_ref_id = ? and task_ref_type = ?
                """,
                (
                    new_state_ref.ref_id,
                    new_state_ref.ref_type,
                    preparation_ref.ref_id,
                    preparation_ref.ref_type,
                    _utc(self.clock()).isoformat(),
                    task_ref.ref_id,
                    task_ref.ref_type,
                ),
            )
            connection.commit()

    def read_lifecycle_state_binding(
        self,
        preparation_ref: DomainRef,
    ) -> tuple[DomainRef, DomainRef, DomainRef] | None:
        if preparation_ref.ref_type != "vasp_structure_review_preparation":
            raise ValueError("structure-review preparation ref type mismatch")
        database_path = _metadata_database_path(self.metadata_profile)
        with sqlite3.connect(database_path) as connection:
            row = connection.execute(
                """
                select
                    task_ref_id,
                    task_ref_type,
                    task_context_ref_id,
                    task_context_ref_type,
                    lifecycle_state_ref_id,
                    lifecycle_state_ref_type
                from structure_review_lifecycle_index
                where preparation_ref_id = ? and preparation_ref_type = ?
                """,
                (preparation_ref.ref_id, preparation_ref.ref_type),
            ).fetchone()
        if row is None:
            return None
        task_ref = DomainRef(ref_id=row[0], ref_type=row[1])
        task_context_ref = DomainRef(ref_id=row[2], ref_type=row[3])
        state_ref = DomainRef(ref_id=row[4], ref_type=row[5])
        self.inspect(state_ref)
        return task_ref, task_context_ref, state_ref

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
        # The envelope is parameterized at runtime by the registered model type.
        envelope_type: Any = ResolvedEvidenceEnvelope
        envelope: ResolvedEvidenceEnvelope[BaseModel] = envelope_type[type(model)].issue(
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
        return envelope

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

    def read_artifact_bytes(self, artifact_ref: DomainRef) -> bytes:
        _, content, _ = self._load_and_verify(artifact_ref)
        return content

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
    ) -> ObjectStoreWriteReceipt:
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
    ) -> ObjectStoreReadReceipt:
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
        context_evidence = self._resolve_authority_context(checked_request)
        context = context_evidence.content if context_evidence is not None else None
        expected_hashes = dict(policy.expected_hashes)
        expected_hashes["authority_policy"] = self.policy_evidence.content_sha256
        if context_evidence is not None:
            expected_hashes.update(
                {
                    "authority_context": context_evidence.content_sha256,
                    "input_candidate": context_evidence.content.input_candidate_sha256,
                    "review_subject": context_evidence.content.review_subject_sha256,
                }
            )
        task_graph_ref = context.task_graph_ref if context is not None else policy.task_graph_ref
        modeling_decision_ref = (
            context.modeling_decision_ref if context is not None else policy.modeling_decision_ref
        )
        task_family = context.task_family if context is not None else policy.task_family
        review_profile = context.review_profile if context is not None else policy.task_family
        engine_rule_profile_ref = policy.engine_rule_profile_ref
        if context is not None:
            registered_profile_ref = dict(policy.engine_rule_profile_by_review_profile).get(
                review_profile
            )
            if registered_profile_ref is None:
                raise EvidenceUntrustedError(
                    "structure-review authority context profile is not registered"
                )
            engine_rule_profile_ref = registered_profile_ref
        snapshot = StructureReviewAuthoritySnapshot(
            task_graph_ref=task_graph_ref,
            modeling_decision_ref=modeling_decision_ref,
            task_decision_ref=(context.task_decision_ref if context is not None else None),
            parent_registry_ref=policy.parent_registry_ref,
            profile_registry_ref=policy.profile_registry_ref,
            task_family=task_family,
            review_profile=review_profile,
            task_intent=context.task_intent if context is not None else policy.task_intent,
            parent_structure_ref=(
                context.parent_structure_ref if context is not None else policy.parent_structure_ref
            ),
            atom_roles=context.atom_roles if context is not None else policy.atom_roles,
            engine_rule_profile_ref=engine_rule_profile_ref,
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
        snapshot_evidence = cast(
            ResolvedEvidenceEnvelope[StructureReviewAuthoritySnapshot],
            self.store.resolve(
                snapshot_ref,
                "structure_review_authority_snapshot",
                _EVIDENCE_SCHEMA_VERSION,
            ),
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
        return cast(
            ResolvedEvidenceEnvelope[StructureReviewAuthorityResolutionReceipt],
            self.store.resolve(
                receipt_ref,
                "structure_review_authority_resolution_receipt",
                _EVIDENCE_SCHEMA_VERSION,
            ),
        )

    def _resolve_authority_context(
        self,
        request: StructureReviewRequest,
    ) -> ResolvedEvidenceEnvelope[StructureReviewAuthorityContext] | None:
        context_ref = request.authority_context_ref
        if context_ref is None:
            if request.invocation_kind.value == "pre_submit":
                raise EvidenceUntrustedError(
                    "pre-submit structure review requires an authority context"
                )
            return None
        evidence = self.store.resolve(
            context_ref,
            "structure_review_authority_context",
            _EVIDENCE_SCHEMA_VERSION,
        )
        context = StructureReviewAuthorityContext.model_validate(
            evidence.content.model_dump(mode="python")
        )
        if context.engine_family != request.engine_family:
            raise EvidenceUntrustedError("structure-review authority context engine mismatch")
        if request.review_subject_ref != context.review_subject_ref:
            raise EvidenceUntrustedError("structure-review authority context subject mismatch")
        if request.input_candidate_ref != context.input_candidate_ref:
            raise EvidenceUntrustedError("structure-review authority context candidate mismatch")
        return ResolvedEvidenceEnvelope[StructureReviewAuthorityContext].model_validate(
            evidence.model_dump(mode="python")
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
        snapshot_evidence = cast(
            ResolvedEvidenceEnvelope[ReviewerAuthoritySnapshot],
            self.store.resolve(
                snapshot_ref,
                "reviewer_authority_snapshot",
                _EVIDENCE_SCHEMA_VERSION,
            ),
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
        return cast(
            ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt],
            self.store.resolve(
                receipt_ref,
                "reviewer_authority_resolution_receipt",
                _EVIDENCE_SCHEMA_VERSION,
            ),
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


def _structure_review_lifecycle_index_migration() -> MetadataStoreMigration:
    return MetadataStoreMigration(
        migration_id="structure-review-metadata.0002.lifecycle-index",
        target_version=2,
        apply_sql=(
            """
            create table structure_review_lifecycle_index (
                task_ref_id text not null,
                task_ref_type text not null,
                task_context_ref_id text not null,
                task_context_ref_type text not null,
                lifecycle_state_ref_id text,
                lifecycle_state_ref_type text,
                preparation_ref_id text,
                preparation_ref_type text,
                generation integer not null,
                updated_at text not null,
                primary key (task_ref_id, task_ref_type),
                unique (preparation_ref_id, preparation_ref_type),
                check (
                    (lifecycle_state_ref_id is null and lifecycle_state_ref_type is null)
                    or
                    (lifecycle_state_ref_id is not null and lifecycle_state_ref_type is not null)
                ),
                check (
                    (preparation_ref_id is null and preparation_ref_type is null)
                    or
                    (preparation_ref_id is not null and preparation_ref_type is not null)
                )
            )
            """,
        ),
        rollback_sql=("drop table structure_review_lifecycle_index",),
    )


def _neb_qualification_index_migration() -> MetadataStoreMigration:
    return MetadataStoreMigration(
        migration_id="structure-review-metadata.0003.neb-qualification-index",
        target_version=3,
        apply_sql=(
            """
            create table structure_review_neb_qualification_index (
                task_ref_id text not null,
                task_ref_type text not null,
                qualification_context_ref_id text not null,
                qualification_context_ref_type text not null,
                latest_result_ref_id text,
                latest_result_ref_type text,
                generation integer not null,
                updated_at text not null,
                primary key (task_ref_id, task_ref_type),
                check (
                    (latest_result_ref_id is null and latest_result_ref_type is null)
                    or
                    (latest_result_ref_id is not null and latest_result_ref_type is not null)
                )
            )
            """,
        ),
        rollback_sql=("drop table structure_review_neb_qualification_index",),
    )


def _vasp_submission_index_migration() -> MetadataStoreMigration:
    return MetadataStoreMigration(
        migration_id="structure-review-metadata.0004.vasp-submission-index",
        target_version=4,
        apply_sql=(
            """
            create table structure_review_vasp_submission_index (
                request_locator text not null,
                request_ref_id text not null,
                request_ref_type text not null,
                resolved_submission_ref_id text not null,
                resolved_submission_ref_type text not null,
                evidence_ref_id text,
                evidence_ref_type text,
                generation integer not null,
                updated_at text not null,
                primary key (request_locator, request_ref_id, request_ref_type),
                unique (resolved_submission_ref_id, resolved_submission_ref_type),
                check (
                    (evidence_ref_id is null and evidence_ref_type is null)
                    or
                    (evidence_ref_id is not null and evidence_ref_type is not null)
                )
            )
            """,
        ),
        rollback_sql=("drop table structure_review_vasp_submission_index",),
    )


def _metadata_database_path(profile: MetadataStoreProfile) -> Path:
    prefix = "sqlite:///"
    if not profile.database_uri.startswith(prefix):
        raise ValueError("structure-review lifecycle index requires local SQLite")
    return Path(profile.database_uri.removeprefix(prefix))


def _canonical_submission_locator(value: str) -> str:
    path = Path(value)
    if not path.is_absolute() or path.is_symlink():
        raise ValueError("VASP submission locator must be an absolute real directory")
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError("VASP submission locator is unavailable") from exc
    if not resolved.is_dir():
        raise ValueError("VASP submission locator must be a directory")
    return str(resolved)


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
