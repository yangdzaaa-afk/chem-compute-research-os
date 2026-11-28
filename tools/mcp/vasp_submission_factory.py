from __future__ import annotations

import base64
import binascii
import json
import os
import re
import sqlite3
import stat
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Literal, Self

from chem_compute_core.contracts import (
    ArtifactRole,
    ComputeAuthorization,
    ExecutionPackage,
    MaterializedInputBundle,
    MaterializedInputFile,
    SecretRef,
)
from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.production_isolation import ProductionIsolationRequirementV1
from chem_compute_ops.structure_review_store import (
    Ed25519SigningIdentity,
    PrivateKeyProtector,
    WindowsDpapiProtector,
)
from chem_compute_vasp.neb_continuation_submission import (
    VaspNebContinuationPreparationReceipt,
    VaspNebContinuationSubmissionError,
    VaspNebContinuationSubmissionIssuer,
    VaspNebContinuationSubmissionPreparer,
    VaspNebContinuationSubmissionReceipt,
)
from chem_compute_vasp.neb_execution_input_approval import VaspNebExecutionInputApprovalV1
from chem_compute_vasp.submission_service import VaspSubmissionResult, read_vasp_submission_result
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from chem_compute_core import (
    AuthorizationTicketModel,
    DomainRef,
    EvidenceInvalidError,
    EvidenceNotFoundError,
    EvidenceUntrustedError,
    MetadataStoreBackend,
    MetadataStoreProfile,
    MonotonicCheckpointAppendRequest,
    MonotonicCheckpointAppendStatus,
    MonotonicCheckpointStorePort,
    ObjectStoreBackend,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    SideEffectLevel,
    SubmissionInputManifest,
)
from chem_compute_ops import (
    Ed25519ProductionIsolationSigningIdentity,
    Ed25519ProductionIsolationTrustProfile,
    Ed25519ProductionIsolationVerifier,
    MonotonicCheckpointAuthorityError,
    OpenSshRemoteCommandExecutor,
    OpenSshScpUploader,
    PostgresqlMonotonicCheckpointStore,
    ProductionSubmissionStagingContextV1,
    ProductionSubmissionStagingSession,
    RemoteJobStartManifestVerifier,
    S3ArtifactStoreAdapter,
    S3RetainedSubmissionObjectStore,
    SignedStructureReviewStore,
    SqliteDurableStateStore,
    SshSlurmRunner,
    SshSlurmTransportProfile,
)
from chem_compute_vasp import (
    VaspResolvedSubmission,
    VaspSubmissionEvidence,
    VaspSubmissionLocatorRequest,
    VaspSubmissionService,
    build_production_vasp_submission_service,
)

try:
    from . import structure_review_factory
    from .servers.authorization import (
        assert_no_reparse_path,
        assert_outside_runtime_roots,
        configured_authorization_context,
        resolve_bound_ticket,
    )
except ImportError:  # Installed MCP imports this module from its runtime root.
    import structure_review_factory  # type: ignore[no-redef]
    from servers.authorization import (  # type: ignore[no-redef]
        assert_no_reparse_path,
        assert_outside_runtime_roots,
        configured_authorization_context,
        resolve_bound_ticket,
    )

_SETTINGS_VERSION = "chem_compute_mcp.vasp_submission_runtime_settings.v2"
_SIGNED_CONFIG_VERSION = "chem_compute_mcp.signed_vasp_submission_runtime_config.v1"
_CREDENTIAL_RECORD_VERSION = "chem_compute_mcp.protected_s3_service_credentials.v1"
_EVIDENCE_SCHEMA_VERSION = "1.0.0"
_REAL_COMPUTE_AUTHORIZATION_SCHEMA_VERSION = "chem_compute.real_compute_authorization.v1"
_SHA256_PATTERN = "^[0-9a-f]{64}$"
_S3_SERVICE_POLICY_ACTIONS = (
    "s3:GetBucketLocation",
    "s3:GetBucketObjectLockConfiguration",
    "s3:GetObject",
    "s3:GetObjectRetention",
    "s3:GetObjectVersion",
    "s3:ListBucket",
    "s3:PutObject",
    "s3:PutObjectRetention",
)
_CATALOG_AUTHORITY_ID = "vasp-submission-runtime-profile-catalog.v1"
_DEFAULT_INSTALLATION_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_INSTALL_ROOT") or Path(__file__).resolve().parents[2]
).resolve()
DEFAULT_CONFIG_PATH = _DEFAULT_INSTALLATION_ROOT / "config" / "vasp-submission-runtime.json"
CONFIG_PATH_ENV = "CHEM_COMPUTE_VASP_SUBMISSION_CONFIG"
_RUNTIME_PROFILE_VERSION = "chem_compute_mcp.vasp_submission_runtime_profile.v1"
_RUNTIME_PROFILE_INDEX_VERSION = "chem_compute_mcp.signed_vasp_submission_runtime_profile_index.v1"
_RUNTIME_PROFILE_RECORD_VERSION = (
    "chem_compute_mcp.signed_vasp_submission_runtime_profile_record.v1"
)
RUNTIME_PROFILE_INDEX_FILENAME = (
    Path(".chem-compute") / "vasp-submission" / "runtime-profile-index.json"
)
RUNTIME_PROFILE_CATALOG_FILENAME = (
    Path(".chem-compute") / "vasp-submission" / "runtime-profile-catalog.jsonl"
)
_RUNTIME_PROFILE_SUBMISSION_REF_TYPES = frozenset(
    {"vasp_submission_request", "materialized_input_bundle"}
)
_RUNTIME_PROFILE_CATALOG_LOCK_TIMEOUT_SECONDS = 10.0
_RUNTIME_PROFILE_CATALOG_INITIALIZATION_LOCK = threading.Lock()


class VaspSubmissionBootstrapError(RuntimeError):
    def __init__(self, blocker: str) -> None:
        super().__init__(blocker)
        self.blocker = blocker


class ProtectedS3ServiceCredentialRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[_CREDENTIAL_RECORD_VERSION] = _CREDENTIAL_RECORD_VERSION
    profile_sha256: str = Field(pattern=_SHA256_PATTERN)
    access_key_secret_id: str = Field(min_length=1)
    access_key_env_var: str = Field(min_length=1)
    secret_key_secret_id: str = Field(min_length=1)
    secret_key_env_var: str = Field(min_length=1)
    session_token_secret_id: str | None = None
    session_token_env_var: str | None = None
    protected_credentials_b64: str = Field(min_length=1)
    policy_sha256: str = Field(pattern=_SHA256_PATTERN)
    allowed_actions: tuple[str, ...] = _S3_SERVICE_POLICY_ACTIONS
    created_at: datetime
    record_sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("profile_sha256", "policy_sha256", "record_sha256")
    @classmethod
    def normalize_credential_digest(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_record(self) -> Self:
        if self.schema_version != _CREDENTIAL_RECORD_VERSION:
            raise ValueError("S3 service credential record version mismatch")
        if self.allowed_actions != _S3_SERVICE_POLICY_ACTIONS:
            raise ValueError("S3 service credentials require the exact no-bypass policy")
        if (self.session_token_secret_id is None) != (self.session_token_env_var is None):
            raise ValueError("S3 session-token credential binding is incomplete")
        _decode_base64(self.protected_credentials_b64, "protected credentials")
        _utc(self.created_at)
        expected = _json_sha256(self.model_dump(mode="json", exclude={"record_sha256"}))
        if self.record_sha256 != expected:
            raise ValueError("S3 service credential record hash mismatch")
        return self


class VaspSubmissionRuntimeSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[_SETTINGS_VERSION] = _SETTINGS_VERSION
    config_id: str = Field(min_length=1)
    runtime_fingerprint_sha256: str = Field(pattern=_SHA256_PATTERN)
    source_commit: str = Field(min_length=40, max_length=40)
    source_dirty_tree_sha256: str = Field(pattern=_SHA256_PATTERN)
    installation_root: Path
    install_manifest_path: Path
    install_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    main_python_executable: Path
    structure_review_runtime_config_path: Path
    structure_review_runtime_config_sha256: str = Field(pattern=_SHA256_PATTERN)
    production_identity_path: Path
    production_identity_record_sha256: str = Field(pattern=_SHA256_PATTERN)
    production_isolation_authority_ref: DomainRef
    production_isolation_verifier_ref: DomainRef
    production_isolation_trust_profile: Ed25519ProductionIsolationTrustProfile
    job_start_verifier_ref: DomainRef
    transport_profile: SshSlurmTransportProfile
    scp_executable: Path
    object_store_profile: ObjectStoreProfile
    object_store_credentials_path: Path
    object_store_credentials_file_sha256: str = Field(pattern=_SHA256_PATTERN)
    object_store_service_policy_sha256: str = Field(pattern=_SHA256_PATTERN)
    object_store_namespace_policy: ObjectStoreNamespacePolicy
    object_store_authorization_ticket: AuthorizationTicketModel
    catalog_authority_profile: MetadataStoreProfile
    catalog_authority_ticket: AuthorizationTicketModel
    retention_days: int = Field(default=365, ge=1)
    attestation_validity_seconds: int = Field(default=300, ge=1, le=3600)
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    issued_at: datetime
    valid_until: datetime

    @classmethod
    def issue(cls, **values: object) -> VaspSubmissionRuntimeSettings:
        provisional = cls.model_construct(
            schema_version=_SETTINGS_VERSION,
            config_id="pending",
            runtime_fingerprint_sha256="0" * 64,
            **values,
        )
        payload = provisional.model_dump(
            mode="json",
            exclude={"config_id", "runtime_fingerprint_sha256"},
        )
        fingerprint = _json_sha256(payload)
        return cls(
            schema_version=_SETTINGS_VERSION,
            config_id=f"vasp-submission-runtime.{fingerprint}",
            runtime_fingerprint_sha256=fingerprint,
            **values,
        )

    @field_validator(
        "runtime_fingerprint_sha256",
        "source_dirty_tree_sha256",
        "install_manifest_sha256",
        "structure_review_runtime_config_sha256",
        "production_identity_record_sha256",
        "object_store_credentials_file_sha256",
        "object_store_service_policy_sha256",
    )
    @classmethod
    def normalize_digest(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_settings(self) -> Self:
        if self.schema_version != _SETTINGS_VERSION:
            raise ValueError("VASP submission runtime settings version mismatch")
        payload = self.model_dump(
            mode="json",
            exclude={"config_id", "runtime_fingerprint_sha256"},
        )
        fingerprint = _json_sha256(payload)
        if (
            self.runtime_fingerprint_sha256 != fingerprint
            or self.config_id != f"vasp-submission-runtime.{fingerprint}"
        ):
            raise ValueError("VASP submission runtime settings fingerprint mismatch")
        _validate_runtime_paths(self)
        _validate_runtime_authority(self)
        issued_at = _utc(self.issued_at)
        valid_until = _utc(self.valid_until)
        if valid_until <= issued_at:
            raise ValueError("VASP submission runtime validity window is empty")
        if valid_until > _utc(self.object_store_authorization_ticket.expires_at):
            raise ValueError("VASP submission runtime outlives object-store authorization")
        authority_profile = self.catalog_authority_profile
        authority_ticket = self.catalog_authority_ticket
        if (
            authority_profile.backend != MetadataStoreBackend.POSTGRESQL
            or not authority_profile.shared_infrastructure_allowed
            or authority_profile.ssl_mode != "verify-full"
            or authority_profile.profile_id == self.object_store_profile.profile_id
            or authority_profile.authorization_ref != authority_ticket.authorization_ticket_id
            or authority_profile.profile_id not in authority_ticket.runner_profile_refs
        ):
            raise ValueError("VASP catalog authority profile binding mismatch")
        if not {
            "storage.monotonic_checkpoint.read",
            "storage.monotonic_checkpoint.append",
        }.issubset(authority_ticket.allowed_actions):
            raise ValueError("VASP catalog authority actions are incomplete")
        if not {
            f"monotonic.read:{authority_profile.profile_id}",
            f"monotonic.append:{authority_profile.profile_id}",
        }.issubset(authority_ticket.allowed_commands):
            raise ValueError("VASP catalog authority commands are incomplete")
        if authority_ticket.target_environment != authority_profile.target_environment:
            raise ValueError("VASP catalog authority environment mismatch")
        if authority_ticket.resource_limits.get("max_storage_mb", 0) < authority_profile.max_storage_mb:
            raise ValueError("VASP catalog authority storage budget is insufficient")
        if valid_until > _utc(authority_ticket.expires_at):
            raise ValueError("VASP submission runtime outlives catalog authority authorization")
        return self


class SignedVaspSubmissionRuntimeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[_SIGNED_CONFIG_VERSION] = _SIGNED_CONFIG_VERSION
    settings: VaspSubmissionRuntimeSettings
    settings_sha256: str = Field(pattern=_SHA256_PATTERN)
    key_id: str = Field(min_length=1)
    issuer_authority_ref: DomainRef
    identity_record_sha256: str = Field(pattern=_SHA256_PATTERN)
    signature_b64: str = Field(min_length=1)

    @field_validator("settings_sha256", "identity_record_sha256")
    @classmethod
    def normalize_digest(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_document(self) -> Self:
        if self.settings_sha256 != sha256(_settings_bytes(self.settings)).hexdigest():
            raise ValueError("VASP submission settings hash mismatch")
        return self

    def signing_bytes(self) -> bytes:
        return _canonical_json_bytes(self.model_dump(mode="json", exclude={"signature_b64"}))


class VaspSubmissionRuntimeProfile(BaseModel):
    """One immutable, request-specific binding for the installed submit factory."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[_RUNTIME_PROFILE_VERSION] = _RUNTIME_PROFILE_VERSION
    profile_sha256: str = Field(pattern=_SHA256_PATTERN)
    project_root: Path
    request_id: str = Field(min_length=1)
    request_locator: Path
    submission_ref: DomainRef
    resolved_submission_ref: DomainRef
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    source_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    staged_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    remote_namespace: str = Field(min_length=1)
    object_namespace: str = Field(pattern=r"^vasp-[0-9a-f]{64}$")
    authorization_ref: DomainRef
    authorization_sha256: str = Field(pattern=_SHA256_PATTERN)
    authorization_expires_at: datetime
    runner_profile_ref: str = Field(min_length=1)
    ticket_runner_profile_ref: str = Field(min_length=1)
    production_isolation_authority_ref: DomainRef
    production_isolation_verifier_ref: DomainRef
    production_isolation_enforcement_profile_ref: DomainRef
    runtime_config_id: str = Field(min_length=1)
    runtime_fingerprint_sha256: str = Field(pattern=_SHA256_PATTERN)
    source_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    install_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    issued_at: datetime
    valid_until: datetime

    @classmethod
    def issue(cls, **values: object) -> VaspSubmissionRuntimeProfile:
        payload = dict(values)
        payload.pop("schema_version", None)
        payload.pop("profile_sha256", None)
        digest = _json_sha256(
            {
                "schema_version": _RUNTIME_PROFILE_VERSION,
                **{key: value for key, value in payload.items() if key != "profile_sha256"},
            }
        )
        return cls.model_validate(
            {
                **payload,
                "schema_version": _RUNTIME_PROFILE_VERSION,
                "profile_sha256": digest,
            }
        )

    @field_validator(
        "profile_sha256",
        "source_manifest_sha256",
        "staged_manifest_sha256",
        "authorization_sha256",
        "runtime_fingerprint_sha256",
        "install_manifest_sha256",
    )
    @classmethod
    def normalize_profile_digest(cls, value: str) -> str:
        return value.lower()

    @field_validator("source_commit")
    @classmethod
    def normalize_profile_commit(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_profile(self) -> Self:
        if self.schema_version != _RUNTIME_PROFILE_VERSION:
            raise ValueError("VASP submission runtime profile version mismatch")
        if not self.request_id.strip() or not self.campaign_id.strip() or not self.task_key.strip():
            raise ValueError("VASP submission runtime profile identifiers are empty")
        if self.submission_ref.ref_type not in _RUNTIME_PROFILE_SUBMISSION_REF_TYPES:
            raise ValueError("VASP submission runtime profile request ref type mismatch")
        if self.resolved_submission_ref.ref_type != "vasp_resolved_submission":
            raise ValueError("VASP submission runtime profile resolved ref type mismatch")
        if not self.project_root.is_absolute() or not self.request_locator.is_absolute():
            raise ValueError("VASP submission runtime profile paths must be absolute")
        _reject_reparse_components(self.project_root, "runtime profile project root")
        project_root = self.project_root.resolve(strict=False)
        request_locator = self.request_locator.resolve(strict=False)
        if self.request_locator.is_symlink() or request_locator.is_symlink():
            raise ValueError("VASP submission runtime profile locator must not be a symlink")
        _reject_reparse_components(self.request_locator, "runtime profile locator")
        _require_within(request_locator, project_root, "runtime profile locator")
        namespace = PurePosixPath(self.remote_namespace)
        if (
            namespace.is_absolute()
            or "\\" in self.remote_namespace
            or namespace.as_posix() != self.remote_namespace
            or any(part in {"", ".", ".."} for part in namespace.parts)
        ):
            raise ValueError("VASP submission runtime profile remote namespace is invalid")
        if self.object_namespace != self.object_namespace.lower():
            raise ValueError("VASP submission runtime profile object namespace is not canonical")
        if self.object_namespace != f"vasp-{self.source_manifest_sha256}":
            raise ValueError(
                "VASP submission runtime profile object namespace must bind source manifest"
            )
        issued_at = _utc(self.issued_at)
        valid_until = _utc(self.valid_until)
        authorization_expires_at = _utc(self.authorization_expires_at)
        if valid_until <= issued_at or valid_until > authorization_expires_at:
            raise ValueError("VASP submission runtime profile validity window is invalid")
        payload = self.model_dump(mode="json", exclude={"profile_sha256"})
        if self.profile_sha256 != _json_sha256(payload):
            raise ValueError("VASP submission runtime profile hash mismatch")
        return self


class SignedVaspSubmissionRuntimeProfileIndex(BaseModel):
    """Signed project-local index of request-specific runtime profiles."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[_RUNTIME_PROFILE_INDEX_VERSION] = _RUNTIME_PROFILE_INDEX_VERSION
    project_root: Path
    profiles: tuple[VaspSubmissionRuntimeProfile, ...] = Field(min_length=1)
    profiles_sha256: str = Field(pattern=_SHA256_PATTERN)
    key_id: str = Field(min_length=1)
    issuer_authority_ref: DomainRef
    identity_record_sha256: str = Field(pattern=_SHA256_PATTERN)
    signature_b64: str = Field(min_length=1)

    @field_validator("profiles_sha256", "identity_record_sha256")
    @classmethod
    def normalize_index_digest(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_index(self) -> Self:
        if self.schema_version != _RUNTIME_PROFILE_INDEX_VERSION:
            raise ValueError("VASP submission runtime profile index version mismatch")
        if not self.project_root.is_absolute():
            raise ValueError("VASP submission runtime profile index root must be absolute")
        _reject_reparse_components(self.project_root, "runtime profile index root")
        project_root = self.project_root.resolve(strict=False)
        request_ids: set[str] = set()
        submission_refs: set[tuple[str, str]] = set()
        resolved_submission_refs: set[tuple[str, str]] = set()
        campaign_tasks: set[tuple[str, str]] = set()
        remote_namespaces: set[str] = set()
        object_namespaces: set[str] = set()
        profile_dumps: list[object] = []
        for profile in self.profiles:
            if profile.project_root.resolve(strict=False) != project_root:
                raise ValueError("runtime profile project roots must match index root")
            if profile.request_id in request_ids:
                raise ValueError("request IDs must be unique")
            request_ids.add(profile.request_id)
            submission_ref = (profile.submission_ref.ref_type, profile.submission_ref.ref_id)
            if submission_ref in submission_refs:
                raise ValueError("submission refs must be unique")
            submission_refs.add(submission_ref)
            resolved_ref = (
                profile.resolved_submission_ref.ref_type,
                profile.resolved_submission_ref.ref_id,
            )
            if resolved_ref in resolved_submission_refs:
                raise ValueError("resolved submission refs must be unique")
            resolved_submission_refs.add(resolved_ref)
            campaign_task = (profile.campaign_id, profile.task_key)
            if campaign_task in campaign_tasks:
                raise ValueError("campaign/task bindings must be unique")
            campaign_tasks.add(campaign_task)
            if profile.remote_namespace in remote_namespaces:
                raise ValueError("remote namespaces must be unique")
            remote_namespaces.add(profile.remote_namespace)
            if profile.object_namespace in object_namespaces:
                raise ValueError("object namespaces must be unique")
            object_namespaces.add(profile.object_namespace)
            profile_dumps.append(profile.model_dump(mode="json"))
        if self.profiles_sha256 != _json_sha256(profile_dumps):
            raise ValueError("VASP submission runtime profile index hash mismatch")
        if not self.signature_b64.strip() or self.signature_b64 == "pending":
            raise ValueError("VASP submission runtime profile index signature is missing")
        return self

    def signing_bytes(self) -> bytes:
        return _canonical_json_bytes(self.model_dump(mode="json", exclude={"signature_b64"}))


class SignedVaspSubmissionRuntimeProfileRecord(BaseModel):
    """One signed, append-only runtime profile record."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[_RUNTIME_PROFILE_RECORD_VERSION] = _RUNTIME_PROFILE_RECORD_VERSION
    sequence: int = Field(ge=1)
    previous_record_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    profile: VaspSubmissionRuntimeProfile
    profile_sha256: str = Field(pattern=_SHA256_PATTERN)
    key_id: str = Field(min_length=1)
    issuer_authority_ref: DomainRef
    identity_record_sha256: str = Field(pattern=_SHA256_PATTERN)
    record_sha256: str = Field(pattern=_SHA256_PATTERN)
    signature_b64: str = Field(min_length=1)

    @field_validator(
        "profile_sha256", "previous_record_sha256", "identity_record_sha256", "record_sha256"
    )
    @classmethod
    def normalize_record_digest(cls, value: str | None) -> str | None:
        return value.lower() if value is not None else None

    @classmethod
    def issue(
        cls,
        *,
        profile: VaspSubmissionRuntimeProfile,
        identity: Ed25519SigningIdentity,
        sequence: int,
        previous_record_sha256: str | None,
    ) -> SignedVaspSubmissionRuntimeProfileRecord:
        checked_profile = VaspSubmissionRuntimeProfile.model_validate(
            profile.model_dump(mode="python")
        )
        if sequence < 1:
            raise ValueError("runtime profile record sequence must be positive")
        if (sequence == 1) != (previous_record_sha256 is None):
            raise ValueError("runtime profile record chain start is invalid")
        if (
            previous_record_sha256 is not None
            and re.fullmatch(_SHA256_PATTERN, previous_record_sha256.lower()) is None
        ):
            raise ValueError("runtime profile previous record hash is invalid")
        values = {
            "schema_version": _RUNTIME_PROFILE_RECORD_VERSION,
            "sequence": sequence,
            "previous_record_sha256": (
                previous_record_sha256.lower() if previous_record_sha256 else None
            ),
            "profile": checked_profile,
            "profile_sha256": checked_profile.profile_sha256,
            "key_id": identity.key_id,
            "issuer_authority_ref": identity.authority_ref,
            "identity_record_sha256": identity.identity_record_sha256,
        }
        record_sha256 = _json_sha256(values)
        unsigned = cls.model_construct(
            **values,
            record_sha256=record_sha256,
            signature_b64="pending",
        )
        return cls.model_validate(
            {
                **values,
                "record_sha256": record_sha256,
                "signature_b64": identity.sign(unsigned.signing_bytes()),
            }
        )

    @model_validator(mode="after")
    def validate_record(self) -> Self:
        if self.schema_version != _RUNTIME_PROFILE_RECORD_VERSION:
            raise ValueError("VASP submission runtime profile record version mismatch")
        if (self.sequence == 1) != (self.previous_record_sha256 is None):
            raise ValueError("VASP submission runtime profile record chain start is invalid")
        if self.profile_sha256 != self.profile.profile_sha256:
            raise ValueError("VASP submission runtime profile record profile hash mismatch")
        payload = self.model_dump(
            mode="json",
            exclude={"record_sha256", "signature_b64"},
        )
        if self.record_sha256 != _json_sha256(payload):
            raise ValueError("VASP submission runtime profile record hash mismatch")
        if not self.signature_b64.strip() or self.signature_b64 == "pending":
            raise ValueError("VASP submission runtime profile record signature is missing")
        return self

    def signing_bytes(self) -> bytes:
        return _canonical_json_bytes(self.model_dump(mode="json", exclude={"signature_b64"}))


class SignedVaspSubmissionRuntimeProfileCatalog(BaseModel):
    """Validated view of an append-only runtime profile record stream."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[_RUNTIME_PROFILE_RECORD_VERSION] = _RUNTIME_PROFILE_RECORD_VERSION
    project_root: Path
    records: tuple[SignedVaspSubmissionRuntimeProfileRecord, ...] = Field(min_length=1)

    @property
    def profiles(self) -> tuple[VaspSubmissionRuntimeProfile, ...]:
        return tuple(record.profile for record in self.records)

    @model_validator(mode="after")
    def validate_catalog(self) -> Self:
        if self.schema_version != _RUNTIME_PROFILE_RECORD_VERSION:
            raise ValueError("VASP submission runtime profile catalog version mismatch")
        if not self.project_root.is_absolute():
            raise ValueError("VASP submission runtime profile catalog root must be absolute")
        _reject_reparse_components(self.project_root, "runtime profile catalog root")
        root = self.project_root.resolve(strict=False)
        previous: str | None = None
        for expected_sequence, record in enumerate(self.records, start=1):
            if record.sequence != expected_sequence:
                raise ValueError("runtime profile catalog sequence is not contiguous")
            if record.previous_record_sha256 != previous:
                raise ValueError("runtime profile catalog chain is not contiguous")
            if record.profile.project_root.resolve(strict=False) != root:
                raise ValueError("runtime profile catalog profile roots must match catalog root")
            previous = record.record_sha256
        _validate_profile_collection(self.profiles, root)
        return self


@dataclass(frozen=True)
class _ProjectSubmissionAuthority:
    project_root: Path
    store: SignedStructureReviewStore
    resolver: _SignedStoreVaspSubmissionResolver
    resolved_ref: DomainRef
    resolved: VaspResolvedSubmission


class _SignedStoreVaspSubmissionResolver:
    def __init__(self, *, store: SignedStructureReviewStore, project_root: Path) -> None:
        self.store = store
        self.project_root = project_root.resolve(strict=True)

    def resolve(self, request: VaspSubmissionLocatorRequest) -> VaspResolvedSubmission:
        checked = VaspSubmissionLocatorRequest.model_validate(request.model_dump(mode="python"))
        source = _canonical_source_locator(checked.submission_locator)
        _require_within(source, self.project_root, "VASP submission locator")
        resolved_ref = self.store.resolve_vasp_submission_ref(
            request_locator=str(source),
            request_ref=checked.submission_ref,
        )
        evidence = self.store.resolve(
            resolved_ref,
            "vasp_resolved_submission",
            _EVIDENCE_SCHEMA_VERSION,
        )
        try:
            resolved = VaspResolvedSubmission.model_validate(
                evidence.content.model_dump(mode="python")
            )
        except (AttributeError, TypeError, ValidationError, ValueError) as exc:
            raise EvidenceInvalidError("stored VASP submission resolution is invalid") from exc
        if (
            resolved.request_ref != checked.submission_ref
            or _canonical_source_locator(resolved.request_locator) != source
            or resolved.source_locator.resolve(strict=True) != source
        ):
            raise EvidenceUntrustedError("stored VASP submission request binding mismatch")
        return resolved


class _SignedStoreVaspSubmissionEvidenceWriter:
    def __init__(
        self,
        *,
        store: SignedStructureReviewStore,
        request: VaspSubmissionLocatorRequest,
        resolved_ref: DomainRef,
    ) -> None:
        self.store = store
        self.request = VaspSubmissionLocatorRequest.model_validate(
            request.model_dump(mode="python")
        )
        self.resolved_ref = resolved_ref

    def record(self, evidence: VaspSubmissionEvidence) -> str:
        checked = VaspSubmissionEvidence.model_validate(evidence.model_dump(mode="python"))
        if checked.request_ref != self.request.submission_ref:
            raise EvidenceUntrustedError("VASP submission evidence request ref mismatch")
        evidence_ref = self.store.write(
            content=checked,
            object_type="vasp_submission_evidence",
            schema_id="schema.vasp_submission_evidence",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
        )
        self.store.record_vasp_submission_evidence_ref(
            request_locator=str(_canonical_source_locator(self.request.submission_locator)),
            request_ref=self.request.submission_ref,
            resolved_submission_ref=self.resolved_ref,
            evidence_ref=evidence_ref,
        )
        return evidence_ref.ref_id


def issue_signed_runtime_config(
    settings: VaspSubmissionRuntimeSettings,
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeConfig:
    values = {
        "settings": settings,
        "settings_sha256": sha256(_settings_bytes(settings)).hexdigest(),
        "key_id": identity.key_id,
        "issuer_authority_ref": identity.authority_ref,
        "identity_record_sha256": identity.identity_record_sha256,
    }
    unsigned = SignedVaspSubmissionRuntimeConfig(**values, signature_b64="pending")
    return unsigned.model_copy(update={"signature_b64": identity.sign(unsigned.signing_bytes())})


def issue_protected_s3_service_credentials(
    *,
    profile: ObjectStoreProfile,
    access_key: str,
    secret_key: str,
    policy_sha256: str,
    protector: PrivateKeyProtector,
    created_at: datetime,
    session_token: str | None = None,
) -> ProtectedS3ServiceCredentialRecord:
    access_ref = profile.access_key_secret_ref
    secret_ref = profile.secret_key_secret_ref
    session_ref = profile.session_token_secret_ref
    if access_ref is None or secret_ref is None:
        raise ValueError("S3 service credential profile is missing secret refs")
    if not access_key or not secret_key:
        raise ValueError("S3 service credentials must not be empty")
    if (session_ref is None) != (session_token is None):
        raise ValueError("S3 service session-token binding mismatch")
    values = {
        "access_key": access_key,
        "secret_key": secret_key,
        "session_token": session_token,
    }
    protected = protector.protect(_canonical_json_bytes(values))
    record_values = {
        "profile_sha256": _json_sha256(profile.model_dump(mode="json")),
        "access_key_secret_id": access_ref.secret_id,
        "access_key_env_var": access_ref.env_var,
        "secret_key_secret_id": secret_ref.secret_id,
        "secret_key_env_var": secret_ref.env_var,
        "session_token_secret_id": session_ref.secret_id if session_ref else None,
        "session_token_env_var": session_ref.env_var if session_ref else None,
        "protected_credentials_b64": base64.b64encode(protected).decode("ascii"),
        "policy_sha256": policy_sha256.lower(),
        "allowed_actions": _S3_SERVICE_POLICY_ACTIONS,
        "created_at": _utc(created_at),
    }
    provisional = ProtectedS3ServiceCredentialRecord.model_construct(
        schema_version=_CREDENTIAL_RECORD_VERSION,
        **record_values,
        record_sha256="0" * 64,
    )
    payload = provisional.model_dump(mode="json", exclude={"record_sha256"})
    return ProtectedS3ServiceCredentialRecord(
        **record_values,
        record_sha256=_json_sha256(payload),
    )


def write_protected_s3_service_credentials(
    path: Path,
    record: ProtectedS3ServiceCredentialRecord,
) -> None:
    target = path.resolve(strict=False)
    data = _canonical_json_bytes(record.model_dump(mode="json")) + b"\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        target.unlink(missing_ok=True)
        raise


def load_protected_s3_service_credentials(
    path: Path,
    *,
    profile: ObjectStoreProfile,
    expected_file_sha256: str,
    expected_policy_sha256: str,
    protector: PrivateKeyProtector,
) -> Callable[[SecretRef], str | None]:
    try:
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != expected_file_sha256.lower():
            raise ValueError("S3 credential file hash mismatch")
        record = ProtectedS3ServiceCredentialRecord.model_validate_json(raw)
        if raw != _canonical_json_bytes(record.model_dump(mode="json")) + b"\n":
            raise ValueError("S3 credential record is not canonical")
        _validate_credential_record_bindings(
            record,
            profile=profile,
            expected_policy_sha256=expected_policy_sha256,
        )
        protected = _decode_base64(record.protected_credentials_b64, "protected credentials")
        values = json.loads(protector.unprotect(protected))
        if set(values) != {"access_key", "secret_key", "session_token"}:
            raise ValueError("S3 credential payload shape mismatch")
        if not isinstance(values["access_key"], str) or not values["access_key"]:
            raise ValueError("S3 access key is invalid")
        if not isinstance(values["secret_key"], str) or not values["secret_key"]:
            raise ValueError("S3 secret key is invalid")
        session_token = values["session_token"]
        if session_token is not None and (not isinstance(session_token, str) or not session_token):
            raise ValueError("S3 session token is invalid")
    except (
        OSError,
        TypeError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValidationError,
        ValueError,
    ) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_object_store_credentials_invalid"
        ) from exc

    resolved = {
        record.access_key_secret_id: (record.access_key_env_var, values["access_key"]),
        record.secret_key_secret_id: (record.secret_key_env_var, values["secret_key"]),
    }
    if record.session_token_secret_id is not None:
        resolved[record.session_token_secret_id] = (
            record.session_token_env_var or "",
            values["session_token"],
        )

    def resolve(ref: SecretRef) -> str | None:
        binding = resolved.get(ref.secret_id)
        if binding is None or binding[0] != ref.env_var:
            return None
        value = binding[1]
        return value if isinstance(value, str) else None

    return resolve


def write_signed_runtime_config(
    path: Path,
    document: SignedVaspSubmissionRuntimeConfig,
    *,
    replace: bool = False,
) -> None:
    target = path.resolve(strict=False)
    data = _canonical_json_bytes(document.model_dump(mode="json")) + b"\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not replace:
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        return
    temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def load_signed_runtime_config(
    path: Path,
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeConfig:
    try:
        raw = path.read_bytes()
        document = SignedVaspSubmissionRuntimeConfig.model_validate_json(raw)
    except FileNotFoundError as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_config_missing") from exc
    except (OSError, ValidationError, ValueError) as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_config_invalid") from exc
    if (
        document.key_id != identity.key_id
        or document.issuer_authority_ref != identity.authority_ref
        or document.identity_record_sha256 != identity.identity_record_sha256
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_identity_mismatch")
    if not identity.verify(document.signing_bytes(), document.signature_b64):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_signature_invalid")
    if _canonical_json_bytes(document.model_dump(mode="json")) + b"\n" != raw:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_config_noncanonical")
    return document


def issue_signed_runtime_profile_index(
    *,
    project_root: Path,
    profiles: tuple[VaspSubmissionRuntimeProfile, ...],
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeProfileIndex:
    """Issue one signed index covering all request-specific runtime profiles."""

    root_input = Path(project_root)
    _reject_reparse_components(root_input, "runtime profile index root")
    root = root_input.resolve(strict=False)
    checked_profiles = tuple(
        VaspSubmissionRuntimeProfile.model_validate(
            profile.model_dump(mode="python")
            if isinstance(profile, VaspSubmissionRuntimeProfile)
            else profile
        )
        for profile in profiles
    )
    if not checked_profiles:
        raise ValueError("VASP submission runtime profile index must not be empty")
    if any(profile.project_root.resolve(strict=False) != root for profile in checked_profiles):
        raise ValueError("runtime profile project roots must match index root")
    profiles_sha256 = _json_sha256(
        [profile.model_dump(mode="json") for profile in checked_profiles]
    )
    values = {
        "schema_version": _RUNTIME_PROFILE_INDEX_VERSION,
        "project_root": root,
        "profiles": checked_profiles,
        "profiles_sha256": profiles_sha256,
        "key_id": identity.key_id,
        "issuer_authority_ref": identity.authority_ref,
        "identity_record_sha256": identity.identity_record_sha256,
    }
    unsigned = SignedVaspSubmissionRuntimeProfileIndex.model_construct(
        **values,
        signature_b64="pending",
    )
    return SignedVaspSubmissionRuntimeProfileIndex.model_validate(
        {
            **values,
            "signature_b64": identity.sign(unsigned.signing_bytes()),
        }
    )


def write_signed_runtime_profile_index(
    path: Path,
    document: SignedVaspSubmissionRuntimeProfileIndex,
) -> None:
    try:
        checked = SignedVaspSubmissionRuntimeProfileIndex.model_validate(
            document.model_dump(mode="python")
        )
    except (AttributeError, TypeError, ValidationError, ValueError) as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_index_invalid") from exc
    try:
        target = _runtime_profile_index_path(checked.project_root)
        _validate_runtime_profile_index_path(path, expected=target)
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_path_invalid"
        ) from exc
    data = _canonical_json_bytes(checked.model_dump(mode="json")) + b"\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    _reject_reparse_components(target, "runtime profile index")
    descriptor: int | None = None
    created = False
    try:
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        created = True
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = None
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_immutable"
        ) from exc
    except Exception:
        if descriptor is not None:
            os.close(descriptor)
        if created:
            target.unlink(missing_ok=True)
        raise


def issue_signed_runtime_profile_record(
    *,
    profile: VaspSubmissionRuntimeProfile,
    identity: Ed25519SigningIdentity,
    sequence: int,
    previous_record_sha256: str | None,
) -> SignedVaspSubmissionRuntimeProfileRecord:
    """Issue one individually signed record for the append-only catalog."""

    return SignedVaspSubmissionRuntimeProfileRecord.issue(
        profile=profile,
        identity=identity,
        sequence=sequence,
        previous_record_sha256=previous_record_sha256,
    )


def append_signed_runtime_profile(
    path: Path,
    *,
    profile: VaspSubmissionRuntimeProfile,
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeProfileRecord:
    """Append one signed profile without replacing existing catalog bytes."""

    checked_profile = VaspSubmissionRuntimeProfile.model_validate(profile.model_dump(mode="python"))
    try:
        target = _runtime_profile_catalog_path(checked_profile.project_root)
        _validate_runtime_profile_catalog_path(path, expected=target)
        target.parent.mkdir(parents=True, exist_ok=True)
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_path_invalid"
        ) from exc

    _reject_reparse_components(target, "runtime profile catalog")
    with _runtime_profile_catalog_lock(target):
        existing: SignedVaspSubmissionRuntimeProfileCatalog | None = None
        if target.exists():
            existing = load_signed_runtime_profile_catalog(target, identity)
            for record in existing.records:
                if record.profile.profile_sha256 == checked_profile.profile_sha256:
                    return record
                if (
                    record.profile.request_id == checked_profile.request_id
                    or record.profile.submission_ref == checked_profile.submission_ref
                    or record.profile.resolved_submission_ref
                    == checked_profile.resolved_submission_ref
                    or (record.profile.campaign_id, record.profile.task_key)
                    == (checked_profile.campaign_id, checked_profile.task_key)
                    or record.profile.remote_namespace == checked_profile.remote_namespace
                    or record.profile.object_namespace == checked_profile.object_namespace
                ):
                    raise VaspSubmissionBootstrapError(
                        "vasp_submission_runtime_profile_catalog_duplicate"
                    )

        sequence = (existing.records[-1].sequence + 1) if existing else 1
        previous = existing.records[-1].record_sha256 if existing else None
        record = issue_signed_runtime_profile_record(
            profile=checked_profile,
            identity=identity,
            sequence=sequence,
            previous_record_sha256=previous,
        )
        data = _canonical_json_bytes(record.model_dump(mode="json")) + b"\n"
        target_existed = target.exists()
        descriptor: int | None = None
        stream = None
        original_size = 0
        try:
            descriptor = os.open(
                target,
                os.O_WRONLY | os.O_CREAT | os.O_APPEND,
                0o600,
            )
            original_size = os.fstat(descriptor).st_size
            stream = os.fdopen(descriptor, "ab")
            descriptor = None
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except Exception:
            try:
                if stream is not None:
                    if target_existed:
                        os.ftruncate(stream.fileno(), original_size)
                    stream.close()
                    stream = None
                elif descriptor is not None:
                    os.close(descriptor)
                    descriptor = None
                if not target_existed:
                    target.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        finally:
            if stream is not None:
                stream.close()
            if descriptor is not None:
                os.close(descriptor)

        return record


def load_signed_runtime_profile_catalog(
    path: Path,
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeProfileCatalog:
    """Load and verify every record in the append-only profile catalog."""

    try:
        candidate = Path(path)
        _validate_runtime_profile_catalog_candidate(candidate)
        _reject_reparse_components(candidate, "runtime profile catalog")
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_path_invalid"
        ) from exc
    try:
        raw = candidate.read_bytes()
    except FileNotFoundError as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_missing"
        ) from exc
    except OSError as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_invalid"
        ) from exc
    if not raw:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_catalog_invalid")

    records: list[SignedVaspSubmissionRuntimeProfileRecord] = []
    for line in raw.splitlines(keepends=True):
        if not line.endswith(b"\n") or not line.strip():
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_noncanonical"
            )
        try:
            record = SignedVaspSubmissionRuntimeProfileRecord.model_validate_json(line)
        except (TypeError, ValidationError, ValueError) as exc:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_invalid"
            ) from exc
        if _canonical_json_bytes(record.model_dump(mode="json")) + b"\n" != line:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_noncanonical"
            )
        if (
            record.key_id != identity.key_id
            or record.issuer_authority_ref != identity.authority_ref
            or record.identity_record_sha256 != identity.identity_record_sha256
        ):
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_identity_mismatch"
            )
        try:
            verified = identity.verify(record.signing_bytes(), record.signature_b64)
        except (AttributeError, TypeError, ValueError):
            verified = False
        if not verified:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_signature_invalid"
            )
        records.append(record)

    try:
        project_root = records[0].profile.project_root.resolve(strict=False)
        expected = _runtime_profile_catalog_path(project_root)
        _validate_runtime_profile_catalog_path(candidate, expected=expected)
        return SignedVaspSubmissionRuntimeProfileCatalog(
            project_root=project_root,
            records=tuple(records),
        )
    except (IndexError, OSError, RuntimeError, ValidationError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_invalid"
        ) from exc


def load_signed_runtime_profile_index(
    path: Path,
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeProfileIndex:
    try:
        candidate = Path(path)
        _validate_runtime_profile_index_candidate(candidate)
        _reject_reparse_components(candidate, "runtime profile index")
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_path_invalid"
        ) from exc
    try:
        raw = candidate.read_bytes()
        document = SignedVaspSubmissionRuntimeProfileIndex.model_validate_json(raw)
    except FileNotFoundError as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_index_missing") from exc
    except (OSError, TypeError, ValidationError, ValueError) as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_index_invalid") from exc
    try:
        expected = _runtime_profile_index_path(document.project_root)
        _validate_runtime_profile_index_path(candidate, expected=expected)
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_path_invalid"
        ) from exc
    if (
        document.key_id != identity.key_id
        or document.issuer_authority_ref != identity.authority_ref
        or document.identity_record_sha256 != identity.identity_record_sha256
    ):
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_identity_mismatch"
        )
    if not identity.verify(document.signing_bytes(), document.signature_b64):
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_signature_invalid"
        )
    if _canonical_json_bytes(document.model_dump(mode="json")) + b"\n" != raw:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_index_noncanonical")
    return document


def _verify_runtime_profile_catalog_identity(
    catalog: SignedVaspSubmissionRuntimeProfileCatalog,
    identity: Ed25519SigningIdentity,
) -> None:
    for record in catalog.records:
        if (
            record.key_id != identity.key_id
            or record.issuer_authority_ref != identity.authority_ref
            or record.identity_record_sha256 != identity.identity_record_sha256
        ):
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_identity_mismatch"
            )
        try:
            verified = identity.verify(record.signing_bytes(), record.signature_b64)
        except (AttributeError, TypeError, ValueError):
            verified = False
        if not verified:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_signature_invalid"
            )


def select_vasp_submission_runtime_profile(
    index: SignedVaspSubmissionRuntimeProfileIndex | SignedVaspSubmissionRuntimeProfileCatalog,
    *,
    identity: Ed25519SigningIdentity,
    request: VaspSubmissionLocatorRequest,
    project_root: Path,
    resolved_submission_ref: DomainRef,
    source_manifest_sha256: str,
    staged_manifest_sha256: str,
    remote_namespace: str,
    object_namespace: str,
    authorization_ref: DomainRef,
    authorization_sha256: str,
    runner_profile_ref: str,
    ticket_runner_profile_ref: str,
    campaign_id: str,
    task_key: str,
    authorization_expires_at: datetime,
    production_isolation_authority_ref: DomainRef,
    production_isolation_verifier_ref: DomainRef,
    production_isolation_enforcement_profile_ref: DomainRef,
    runtime_config_id: str,
    runtime_fingerprint_sha256: str,
    source_commit: str,
    install_manifest_sha256: str,
    now: datetime | None = None,
) -> VaspSubmissionRuntimeProfile:
    """Select one signed profile and verify every request/runtime binding."""

    try:
        checked_index: SignedVaspSubmissionRuntimeProfileIndex | None = None
        checked_catalog: SignedVaspSubmissionRuntimeProfileCatalog | None = None
        if isinstance(index, SignedVaspSubmissionRuntimeProfileCatalog):
            checked_catalog = SignedVaspSubmissionRuntimeProfileCatalog.model_validate(
                index.model_dump(mode="python")
            )
        else:
            checked_index = SignedVaspSubmissionRuntimeProfileIndex.model_validate(
                index.model_dump(mode="python")
            )
        checked_request = VaspSubmissionLocatorRequest.model_validate(
            request.model_dump(mode="python")
        )
    except (AttributeError, TypeError, ValidationError, ValueError) as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_invalid") from exc

    try:
        if checked_catalog is not None:
            _verify_runtime_profile_catalog_identity(checked_catalog, identity)
        else:
            assert checked_index is not None
            identity_matches = (
                checked_index.key_id == identity.key_id
                and checked_index.issuer_authority_ref == identity.authority_ref
                and checked_index.identity_record_sha256 == identity.identity_record_sha256
            )
            if not identity_matches:
                raise VaspSubmissionBootstrapError(
                    "vasp_submission_runtime_profile_index_identity_mismatch"
                )
            if not identity.verify(checked_index.signing_bytes(), checked_index.signature_b64):
                raise VaspSubmissionBootstrapError(
                    "vasp_submission_runtime_profile_index_signature_invalid"
                )
    except VaspSubmissionBootstrapError:
        raise
    except (AttributeError, TypeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_signature_invalid"
        ) from exc

    expected_root = Path(project_root).resolve(strict=False)
    profile_root = (
        checked_catalog.project_root if checked_catalog is not None else checked_index.project_root  # type: ignore[union-attr]
    )
    profiles = checked_catalog.profiles if checked_catalog is not None else checked_index.profiles  # type: ignore[union-attr]
    if profile_root.resolve(strict=False) != expected_root:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_project_binding_mismatch"
        )
    try:
        source = _canonical_source_locator(checked_request.submission_locator)
        _require_within(source, expected_root, "runtime profile request locator")
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_project_binding_mismatch"
        ) from exc

    matches = tuple(
        profile for profile in profiles if profile.request_id == checked_request.request_id
    )
    if not matches:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_request_missing")
    if len(matches) != 1:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_duplicate_request")
    profile = matches[0]

    def require(condition: bool, blocker: str) -> None:
        if not condition:
            raise VaspSubmissionBootstrapError(
                f"vasp_submission_runtime_profile_{blocker}_mismatch"
            )

    require(profile.project_root.resolve(strict=False) == expected_root, "project")
    require(profile.request_locator.resolve(strict=False) == source, "locator")
    require(profile.submission_ref == checked_request.submission_ref, "ref")
    require(profile.resolved_submission_ref == resolved_submission_ref, "resolved_ref")
    require(profile.source_manifest_sha256 == source_manifest_sha256.lower(), "manifest")
    require(profile.staged_manifest_sha256 == staged_manifest_sha256.lower(), "staged_manifest")
    require(profile.remote_namespace == remote_namespace, "namespace")
    require(profile.object_namespace == object_namespace, "object_namespace")
    require(profile.authorization_ref == authorization_ref, "authorization")
    require(profile.authorization_sha256 == authorization_sha256.lower(), "authorization_hash")
    require(profile.runner_profile_ref == runner_profile_ref, "runner")
    require(profile.ticket_runner_profile_ref == ticket_runner_profile_ref, "ticket_runner")
    require(profile.campaign_id == campaign_id, "campaign")
    require(profile.task_key == task_key, "task")
    require(
        _utc(profile.authorization_expires_at) == _utc(authorization_expires_at),
        "authorization_expiry",
    )
    require(
        profile.production_isolation_authority_ref == production_isolation_authority_ref,
        "production_isolation_authority",
    )
    require(
        profile.production_isolation_verifier_ref == production_isolation_verifier_ref,
        "production_isolation_verifier",
    )
    require(
        profile.production_isolation_enforcement_profile_ref
        == production_isolation_enforcement_profile_ref,
        "production_isolation_enforcement",
    )
    require(profile.runtime_config_id == runtime_config_id, "runtime_config")
    require(
        profile.runtime_fingerprint_sha256 == runtime_fingerprint_sha256.lower(),
        "runtime_fingerprint",
    )
    require(profile.source_commit == source_commit.lower(), "source_commit")
    require(
        profile.install_manifest_sha256 == install_manifest_sha256.lower(),
        "install_manifest",
    )
    try:
        current = _utc(now or datetime.now(UTC))
    except ValueError as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_time_invalid") from exc
    if current < _utc(profile.issued_at):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_not_yet_valid")
    if current >= _utc(profile.valid_until) or current >= _utc(profile.authorization_expires_at):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_expired")
    return profile


def _authorization_sha256(authorization: ComputeAuthorization) -> str:
    return _json_sha256(authorization.model_dump(mode="json"))


def _catalog_authority_store(
    settings: VaspSubmissionRuntimeSettings,
) -> MonotonicCheckpointStorePort:
    try:
        return PostgresqlMonotonicCheckpointStore(
            settings.catalog_authority_profile,
            ticket=settings.catalog_authority_ticket,
            operator=settings.operator,
            purpose="VASP runtime profile catalog anti-rollback authority",
        )
    except (TypeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_catalog_authority_profile_invalid"
        ) from exc


def _runtime_profile_catalog_partition_key(project_root: Path) -> str:
    root = Path(project_root).resolve(strict=False)
    return sha256(_canonical_json_bytes({"project_root": str(root)})).hexdigest()


def _verify_runtime_profile_catalog_authority(
    catalog: SignedVaspSubmissionRuntimeProfileCatalog,
    store: MonotonicCheckpointStorePort,
) -> None:
    partition_key = _runtime_profile_catalog_partition_key(catalog.project_root)
    try:
        latest = store.read_latest_for_partition(_CATALOG_AUTHORITY_ID, partition_key)
        authority_head = store.read_latest(_CATALOG_AUTHORITY_ID)
    except MonotonicCheckpointAuthorityError as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_catalog_authority_unavailable"
        ) from exc
    last_record = catalog.records[-1]
    if (
        latest is None
        or authority_head is None
        or latest.partition_sequence != last_record.sequence
        or latest.partition_record_sha256 != last_record.record_sha256
        or latest.sequence > authority_head.sequence
    ):
        raise VaspSubmissionBootstrapError(
            "vasp_submission_catalog_authority_mismatch"
        )


def _advance_runtime_profile_catalog_authority(
    store: MonotonicCheckpointStorePort,
    *,
    partition_head: object | None,
    partition_key: str,
    record: SignedVaspSubmissionRuntimeProfileRecord,
) -> None:
    expected_partition_sequence = (
        0 if partition_head is None else partition_head.partition_sequence
    )
    expected_partition_sha256 = (
        None if partition_head is None else partition_head.partition_record_sha256
    )
    if (
        record.sequence != expected_partition_sequence + 1
        or record.previous_record_sha256 != expected_partition_sha256
    ):
        raise VaspSubmissionBootstrapError(
            "vasp_submission_catalog_authority_mismatch"
        )

    for _attempt in range(3):
        try:
            latest = store.read_latest(_CATALOG_AUTHORITY_ID)
            current_partition = store.read_latest_for_partition(
                _CATALOG_AUTHORITY_ID,
                partition_key,
            )
            if current_partition is not None and (
                current_partition.partition_sequence == record.sequence
                and current_partition.partition_record_sha256 == record.record_sha256
            ):
                return
            if not _partition_head_matches(
                current_partition,
                expected_partition_sequence,
                expected_partition_sha256,
            ):
                raise VaspSubmissionBootstrapError(
                    "vasp_submission_catalog_authority_conflict"
                )
            request = MonotonicCheckpointAppendRequest(
                authority_id=_CATALOG_AUTHORITY_ID,
                expected_sequence=0 if latest is None else latest.sequence,
                expected_record_sha256=None if latest is None else latest.record_sha256,
                partition_key=partition_key,
                expected_partition_sequence=expected_partition_sequence,
                expected_partition_record_sha256=expected_partition_sha256,
                next_partition_record_sha256=record.record_sha256,
            )
            receipt = store.append(request)
        except MonotonicCheckpointAuthorityError as exc:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_catalog_authority_unavailable"
            ) from exc
        if receipt.status is MonotonicCheckpointAppendStatus.CONFLICT:
            if "authority_sequence_conflict" in receipt.blockers:
                continue
            raise VaspSubmissionBootstrapError(
                "vasp_submission_catalog_authority_conflict"
            )
        if (
            receipt.latest is None
            or receipt.latest.partition_key != partition_key
            or receipt.latest.partition_sequence != record.sequence
            or receipt.latest.partition_record_sha256 != record.record_sha256
        ):
            raise VaspSubmissionBootstrapError(
                "vasp_submission_catalog_authority_mismatch"
            )
        return
    raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_conflict")


def _partition_head_matches(
    current: object | None,
    sequence: int,
    record_sha256: str | None,
) -> bool:
    current_sequence = 0 if current is None else current.partition_sequence
    current_sha256 = None if current is None else current.partition_record_sha256
    return (current_sequence, current_sha256) == (sequence, record_sha256)


def issue_vasp_submission_runtime_profile(
    request: VaspSubmissionLocatorRequest,
    *,
    now: datetime | None = None,
) -> SignedVaspSubmissionRuntimeProfileRecord:
    """Resolve one project submission and append its signed runtime profile."""

    checked_request = VaspSubmissionLocatorRequest.model_validate(request.model_dump(mode="python"))
    review_settings, review_identity = _load_structure_review_runtime()
    config_path = Path(os.environ.get(CONFIG_PATH_ENV, str(DEFAULT_CONFIG_PATH)))
    document = load_signed_runtime_config(config_path, review_identity)
    settings = document.settings
    _validate_installed_runtime(settings, review_settings=review_settings)
    catalog_authority = _catalog_authority_store(settings)
    authority = _resolve_project_submission_authority(
        checked_request,
        review_settings=review_settings,
        review_identity=review_identity,
    )
    resolved = authority.resolved
    staged_manifest = _staged_manifest(
        resolved.expected_local_manifest,
        namespace=resolved.remote_namespace,
    )
    production_identity = _load_production_identity(settings)
    _validate_submission_bindings(
        settings=settings,
        resolved=resolved,
        staged_manifest=staged_manifest,
        production_identity=production_identity,
    )
    try:
        issued_at = _utc(now or datetime.now(UTC))
    except ValueError as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_time_invalid") from exc
    valid_until = min(_utc(settings.valid_until), _utc(resolved.authorization.expires_at))
    if issued_at < _utc(settings.issued_at):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_not_yet_valid")
    if issued_at >= valid_until:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_expired")
    catalog_path = _runtime_profile_catalog_path(authority.project_root)
    partition_key = _runtime_profile_catalog_partition_key(authority.project_root)
    try:
        existing_catalog = (
            load_signed_runtime_profile_catalog(catalog_path, review_identity)
            if catalog_path.exists()
            else None
        )
        partition_head = catalog_authority.read_latest_for_partition(
            _CATALOG_AUTHORITY_ID,
            partition_key,
        )
    except MonotonicCheckpointAuthorityError as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_catalog_authority_unavailable"
        ) from exc
    if existing_catalog is None:
        if partition_head is not None:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_catalog_authority_mismatch"
            )
    else:
        last_record = existing_catalog.records[-1]
        if (
            partition_head is None
            or partition_head.partition_sequence != last_record.sequence
            or partition_head.partition_record_sha256 != last_record.record_sha256
        ):
            expected_sequence = 0 if partition_head is None else partition_head.partition_sequence
            expected_sha256 = (
                None if partition_head is None else partition_head.partition_record_sha256
            )
            if (
                last_record.sequence != expected_sequence + 1
                or last_record.previous_record_sha256 != expected_sha256
            ):
                raise VaspSubmissionBootstrapError(
                    "vasp_submission_catalog_authority_mismatch"
                )
            # A prior attempt may have durably appended the signed catalog
            # record but lost the response while advancing PostgreSQL. Finish
            # only that exact one-record continuation before issuing another.
            _advance_runtime_profile_catalog_authority(
                catalog_authority,
                partition_head=partition_head,
                partition_key=partition_key,
                record=last_record,
            )
            return last_record
    profile = VaspSubmissionRuntimeProfile.issue(
        project_root=authority.project_root,
        request_id=checked_request.request_id,
        request_locator=_canonical_source_locator(checked_request.submission_locator),
        submission_ref=checked_request.submission_ref,
        resolved_submission_ref=authority.resolved_ref,
        campaign_id=resolved.campaign_id,
        task_key=resolved.task_key,
        source_manifest_sha256=resolved.expected_local_manifest.content_sha256,
        staged_manifest_sha256=staged_manifest.content_sha256,
        remote_namespace=resolved.remote_namespace,
        object_namespace=_request_object_store_namespace_policy(settings, resolved).namespace_id,
        authorization_ref=resolved.authorization.ref(),
        authorization_sha256=_authorization_sha256(resolved.authorization),
        authorization_expires_at=resolved.authorization.expires_at,
        runner_profile_ref=resolved.runner_profile_ref,
        ticket_runner_profile_ref=resolved.ticket_runner_profile_ref,
        production_isolation_authority_ref=settings.production_isolation_authority_ref,
        production_isolation_verifier_ref=settings.production_isolation_verifier_ref,
        production_isolation_enforcement_profile_ref=(
            settings.production_isolation_trust_profile.enforcement_profile_ref
        ),
        runtime_config_id=settings.config_id,
        runtime_fingerprint_sha256=settings.runtime_fingerprint_sha256,
        source_commit=settings.source_commit,
        install_manifest_sha256=settings.install_manifest_sha256,
        issued_at=issued_at,
        valid_until=valid_until,
    )
    record = append_signed_runtime_profile(
        catalog_path,
        profile=profile,
        identity=review_identity,
    )
    if existing_catalog is not None and record == existing_catalog.records[-1]:
        return record
    _advance_runtime_profile_catalog_authority(
        catalog_authority,
        partition_head=partition_head,
        partition_key=partition_key,
        record=record,
    )
    return record


def _select_project_submission_runtime(
    *,
    checked_request: VaspSubmissionLocatorRequest,
    settings: VaspSubmissionRuntimeSettings,
    authority: _ProjectSubmissionAuthority,
    review_identity: Ed25519SigningIdentity,
    catalog_authority: MonotonicCheckpointStorePort | None,
    verify_catalog_authority: bool = True,
    now: datetime | None = None,
) -> SubmissionInputManifest:
    resolved = authority.resolved
    staged_manifest = _staged_manifest(
        resolved.expected_local_manifest,
        namespace=resolved.remote_namespace,
    )
    try:
        catalog_path = _runtime_profile_catalog_path(authority.project_root)
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_path_invalid"
        ) from exc
    # Once the append-only catalog is the active source, its absence is a
    # configuration failure. Falling back to the legacy index could resurrect
    # a signed but superseded profile after the current catalog is removed.
    if catalog_path.is_symlink():
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_catalog_path_invalid")
    if not catalog_path.exists():
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_catalog_missing")
    runtime_profile_source = load_signed_runtime_profile_catalog(
        catalog_path,
        review_identity,
    )
    if verify_catalog_authority:
        if catalog_authority is None:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_catalog_authority_unavailable"
            )
        _verify_runtime_profile_catalog_authority(
            runtime_profile_source,
            catalog_authority,
        )
    select_vasp_submission_runtime_profile(
        runtime_profile_source,
        identity=review_identity,
        request=checked_request,
        project_root=authority.project_root,
        resolved_submission_ref=authority.resolved_ref,
        source_manifest_sha256=resolved.expected_local_manifest.content_sha256,
        staged_manifest_sha256=staged_manifest.content_sha256,
        remote_namespace=resolved.remote_namespace,
        object_namespace=_request_object_store_namespace_policy(settings, resolved).namespace_id,
        authorization_ref=resolved.authorization.ref(),
        authorization_sha256=_authorization_sha256(resolved.authorization),
        runner_profile_ref=resolved.runner_profile_ref,
        ticket_runner_profile_ref=resolved.ticket_runner_profile_ref,
        campaign_id=resolved.campaign_id,
        task_key=resolved.task_key,
        authorization_expires_at=resolved.authorization.expires_at,
        production_isolation_authority_ref=settings.production_isolation_authority_ref,
        production_isolation_verifier_ref=settings.production_isolation_verifier_ref,
        production_isolation_enforcement_profile_ref=(
            settings.production_isolation_trust_profile.enforcement_profile_ref
        ),
        runtime_config_id=settings.config_id,
        runtime_fingerprint_sha256=settings.runtime_fingerprint_sha256,
        source_commit=settings.source_commit,
        install_manifest_sha256=settings.install_manifest_sha256,
        now=now,
    )
    return staged_manifest


def build_vasp_submission_service(
    request: VaspSubmissionLocatorRequest,
) -> VaspSubmissionService:
    checked_request = VaspSubmissionLocatorRequest.model_validate(request.model_dump(mode="python"))
    review_settings, review_identity = _load_structure_review_runtime()
    config_path = Path(os.environ.get(CONFIG_PATH_ENV, str(DEFAULT_CONFIG_PATH)))
    document = load_signed_runtime_config(config_path, review_identity)
    settings = document.settings
    _validate_installed_runtime(settings, review_settings=review_settings)
    authority = _resolve_project_submission_authority(
        checked_request,
        review_settings=review_settings,
        review_identity=review_identity,
    )
    resolved = authority.resolved
    catalog_authority = _catalog_authority_store(settings)
    staged_manifest = _select_project_submission_runtime(
        checked_request=checked_request,
        settings=settings,
        authority=authority,
        review_identity=review_identity,
        catalog_authority=catalog_authority,
    )
    production_identity = _load_production_identity(settings)
    secret_resolver = _load_object_store_secret_resolver(settings)
    _validate_submission_bindings(
        settings=settings,
        resolved=resolved,
        staged_manifest=staged_manifest,
        production_identity=production_identity,
    )

    executor = OpenSshRemoteCommandExecutor(settings.transport_profile)
    uploader = OpenSshScpUploader(
        transport_profile=settings.transport_profile,
        scp_executable=str(settings.scp_executable),
    )
    s3_adapter = S3ArtifactStoreAdapter(
        settings.object_store_profile,
        ticket=settings.object_store_authorization_ticket,
        operator=settings.operator,
        purpose=settings.purpose,
        secret_resolver=secret_resolver,
    )
    retained_store = S3RetainedSubmissionObjectStore(
        adapter=s3_adapter,
        namespace_policy=_request_object_store_namespace_policy(settings, resolved),
        ticket=settings.object_store_authorization_ticket,
        operator=settings.operator,
        purpose=settings.purpose,
        producer_ref=authority.resolved_ref.ref_id,
        producing_run_id=checked_request.request_id,
    )
    state_root = authority.project_root / ".chem-compute" / "vasp-submission"
    staging = ProductionSubmissionStagingSession(
        project_root=authority.project_root,
        descriptor_root=state_root / "staging",
        context=ProductionSubmissionStagingContextV1(
            request_id=checked_request.request_id,
            campaign_id=resolved.campaign_id,
            task_key=resolved.task_key,
            source_locator=resolved.source_locator,
            source_ref=resolved.source_ref,
            expected_local_manifest=resolved.expected_local_manifest,
            expected_staged_manifest=staged_manifest,
            authorization=resolved.authorization,
            runner_profile_ref=resolved.runner_profile_ref,
            production_isolation_requirement=resolved.production_isolation_requirement,
            job_start_verifier_ref=settings.job_start_verifier_ref,
            remote_workdir=str(
                PurePosixPath(settings.transport_profile.remote_root)
                / PurePosixPath(resolved.remote_namespace)
            ),
        ),
        retained_store=retained_store,
        transport_profile=settings.transport_profile,
        executor=executor,
        uploader=uploader,
        signing_identity=production_identity,
        retention_days=settings.retention_days,
        attestation_validity_seconds=settings.attestation_validity_seconds,
    )
    state_store = SqliteDurableStateStore(database_path=state_root / "state.sqlite3")
    runner = SshSlurmRunner(
        transport_profile=settings.transport_profile,
        executor=executor,
        state_store=state_store,
        state_namespace="vasp_submission",
    )
    isolation_verifier = Ed25519ProductionIsolationVerifier(
        verifier_ref=settings.production_isolation_verifier_ref,
        trust_profiles=(settings.production_isolation_trust_profile,),
    )
    job_start_verifier = RemoteJobStartManifestVerifier(
        verifier_ref=settings.job_start_verifier_ref,
        transport_profile=settings.transport_profile,
        executor=executor,
        authorization=resolved.authorization,
        manifest_resolver=staging,
    )
    evidence_writer = _SignedStoreVaspSubmissionEvidenceWriter(
        store=authority.store,
        request=checked_request,
        resolved_ref=authority.resolved_ref,
    )
    return build_production_vasp_submission_service(
        resolver=authority.resolver,
        staging=staging,
        runner=runner,
        evidence_writer=evidence_writer,
        production_isolation_verifier=isolation_verifier,
        state_store=state_store,
        job_start_verifier=job_start_verifier,
    )


@dataclass(frozen=True)
class VaspSubmissionOutputSource:
    submission: VaspSubmissionResult
    authorization: ComputeAuthorization
    runner: SshSlurmRunner
    source_sha256: str
    project_root: Path | None = None
    state_database: Path | None = None
    evidence_root: Path | None = None


def build_vasp_submission_output_source(
    request: VaspSubmissionLocatorRequest, *, writable: bool = False
) -> VaspSubmissionOutputSource:
    """Recover signed original acceptance; never construct staging/S3 or submit.

    A writable store is only for an explicit first collection. Historical source
    recovery and byte reads use SQLite mode=ro, including their constructors.
    Current runtime/profile validity remains required; no authority is renewed.
    """
    return _build_vasp_submission_output_source(request, writable=writable)


def build_vasp_materialized_output_source(
    request: VaspSubmissionLocatorRequest,
) -> VaspSubmissionOutputSource:
    """Recover retained signed history for local parsing, with transport disabled.

    Original signed configuration and identity must still be available. This
    reader cannot renew execution authority or reconstruct a lost configuration.
    """
    return _build_vasp_submission_output_source(request, materialized_only=True)


@dataclass(frozen=True)
class _NoOutputTransport:
    transport_profile: SshSlurmTransportProfile

    def run(self, *args: object, **kwargs: object) -> None:
        raise VaspSubmissionBootstrapError("vasp_materialized_source_transport_forbidden")


def _build_vasp_submission_output_source(
    request: VaspSubmissionLocatorRequest,
    *,
    writable: bool = False,
    materialized_only: bool = False,
) -> VaspSubmissionOutputSource:
    if materialized_only and writable:
        raise VaspSubmissionBootstrapError("vasp_materialized_source_write_forbidden")
    request = VaspSubmissionLocatorRequest.model_validate_json(request.model_dump_json())
    review_settings, identity = (
        _load_structure_review_runtime_for_read()
        if materialized_only
        else _load_structure_review_runtime()
    )
    document = load_signed_runtime_config(
        Path(os.environ.get(CONFIG_PATH_ENV, str(DEFAULT_CONFIG_PATH))), identity
    )
    settings = document.settings
    if not materialized_only:
        _validate_installed_runtime(settings, review_settings=review_settings)
    authority = _resolve_project_submission_authority(
        request, review_settings=review_settings, review_identity=identity
    )
    database = authority.project_root / ".chem-compute" / "vasp-submission" / "state.sqlite3"
    # Execution requires the configured external evidence scope even for bytes
    # that remain in memory. No recovery may redirect into source/install roots.
    output_context = configured_authorization_context(
        {"project_root": str(authority.project_root)}, create_directories=False
    )
    assert_outside_runtime_roots(database)
    assert_no_reparse_path(authority.project_root, database)
    readonly = SqliteDurableStateStore(database_path=database, read_only=True)
    submission = read_vasp_submission_result(
        state_store=readonly, request=request, resolved=authority.resolved
    )
    evidence_ref = authority.store.read_vasp_submission_evidence_ref(
        request_locator=submission.request.submission_locator,
        request_ref=submission.request.submission_ref,
        resolved_submission_ref=authority.resolved_ref,
    )
    if evidence_ref is None or evidence_ref.ref_id != submission.evidence_ref:
        raise VaspSubmissionBootstrapError("vasp_submission_original_evidence_missing")
    envelope = authority.store.resolve(
        evidence_ref, "vasp_submission_evidence", _EVIDENCE_SCHEMA_VERSION
    )
    evidence = VaspSubmissionEvidence.model_validate(envelope.content.model_dump(mode="python"))
    if (
        evidence.request_ref != submission.request.submission_ref
        or evidence.gate != submission.gate
        or evidence.runner_result != submission.runner_result
        or evidence.scheduler_job_id != submission.scheduler_job_id
        or evidence.saga.campaign_id != submission.saga.campaign_id
        or evidence.saga.task_key != submission.saga.task_key
        or evidence.saga.state.value != "job_bound"
        or any(
            getattr(evidence.saga, name) != getattr(submission.saga, name)
            for name in (
                "gate_decision_sha256",
                "staged_manifest_sha256",
                "authorization_ref",
                "runner_profile_ref",
                "scheduler_job_id",
            )
        )
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_original_evidence_mismatch")
    historical_time = None
    if materialized_only:
        # Only the original verified signed evidence may supply this clock.
        # Store read receipts and current project/evidence scope remain current.
        historical_time = evidence.recorded_at
        if _utc(historical_time) < _utc(evidence.gate.request.requested_at):
            raise VaspSubmissionBootstrapError("vasp_materialized_source_time_before_submission")
        _validate_materialized_runtime(
            settings, review_settings=review_settings, recorded_at=historical_time
        )
    selection = dict(
        checked_request=submission.request,
        settings=settings,
        authority=authority,
        review_identity=identity,
        catalog_authority=None if materialized_only else _catalog_authority_store(settings),
        verify_catalog_authority=not materialized_only,
    )
    if materialized_only:
        selection["now"] = historical_time
    _select_project_submission_runtime(**selection)
    runner = SshSlurmRunner(
        transport_profile=settings.transport_profile,
        executor=(
            _NoOutputTransport(settings.transport_profile)
            if materialized_only
            else OpenSshRemoteCommandExecutor(settings.transport_profile)
        ),
        state_store=readonly,
        state_namespace="vasp_submission",
    )
    native = submission.runner_result
    assert native is not None and native.run_handle is not None
    binding = native.run_handle.remote_execution_binding
    resolved = authority.resolved
    expected_staged = _staged_manifest(
        resolved.expected_local_manifest, namespace=resolved.remote_namespace
    )
    gate = submission.gate
    if (
        binding is None
        or gate is None
        or gate.request.expected_local_manifest != resolved.expected_local_manifest
        or gate.request.expected_staged_manifest != expected_staged
        or gate.request.authorization_ref != resolved.authorization.authorization_id
        or gate.request.runner_profile_ref != resolved.runner_profile_ref
        or binding.namespace != resolved.remote_namespace
        or binding.remote_workdir
        != str(PurePosixPath(settings.transport_profile.remote_root) / resolved.remote_namespace)
        or binding.staged_manifest_sha256 != expected_staged.content_sha256
        or binding.staged_ref != gate.request.expected_staged_ref
        or binding.staged_readback_receipt_id != gate.request.staged_readback.receipt_id
        or gate.request.final_input_approval != resolved.final_input_approval
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_original_source_binding_mismatch")
    if runner.read_submission(native.run_handle) != native:
        raise VaspSubmissionBootstrapError("vasp_submission_original_runner_mismatch")
    source_sha256 = durable_state_payload_sha256(
        {
            "runtime": document.model_dump(mode="json"),
            "resolved_ref": authority.resolved_ref.model_dump(mode="json"),
            "resolved": authority.resolved.model_dump(mode="json"),
            "submission": submission.model_dump(mode="json"),
            "evidence_ref": evidence_ref.model_dump(mode="json"),
            "evidence": evidence.model_dump(mode="json"),
        }
    )
    if writable:
        # Only after every original source has been checked in read-only mode.
        runner = SshSlurmRunner(
            transport_profile=settings.transport_profile,
            executor=runner.executor,
            state_store=SqliteDurableStateStore(database_path=database, initialize=False),
            state_namespace="vasp_submission",
        )
        if runner.read_submission(native.run_handle) != native:
            raise VaspSubmissionBootstrapError("vasp_submission_original_runner_mismatch")
    return VaspSubmissionOutputSource(
        submission=submission,
        authorization=authority.resolved.authorization.model_copy(deep=True),
        runner=runner,
        source_sha256=source_sha256,
        project_root=authority.project_root,
        state_database=database,
        evidence_root=Path(output_context["evidence_root"]),
    )


def prepare_vasp_neb_continuation_submission(
    *,
    submission_locator: str,
    approval_ref: DomainRef,
    authorization_ticket_path: str,
    ticket_root: str | None,
) -> VaspNebContinuationPreparationReceipt:
    """Write one signed preparation from a root-bound authorization and NEB approval."""

    if approval_ref.ref_type != "vasp_neb_execution_input_approval":
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_approval_ref_invalid")
    source = _canonical_source_locator(submission_locator)
    review_settings, review_identity = _load_structure_review_runtime()
    config_path = Path(os.environ.get(CONFIG_PATH_ENV, str(DEFAULT_CONFIG_PATH)))
    document = load_signed_runtime_config(config_path, review_identity)
    settings = document.settings
    _validate_installed_runtime(settings, review_settings=review_settings)
    candidates = tuple(
        candidate
        for candidate in (source, *source.parents)
        if (
            candidate / ".chem-compute" / "structure-review" / "metadata" / "authority.sqlite3"
        ).is_file()
    )
    if not candidates:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_missing")

    matches: list[VaspNebContinuationPreparationReceipt] = []
    failures: list[str] = []
    for project_root in candidates:
        try:
            store = structure_review_factory.build_structure_review_store(
                review_settings,
                review_identity,
                project_root=project_root,
            )
            approval = _resolve_neb_continuation_approval(store, approval_ref)
            authorization, remote_namespace = _resolve_neb_continuation_authorization(
                authorization_ticket_path=authorization_ticket_path,
                ticket_root=ticket_root,
                settings=settings,
                project_root=project_root,
                approval=approval,
            )
            resolved = _build_neb_continuation_resolved_submission(
                source=source,
                approval=approval,
                authorization=authorization,
                remote_namespace=remote_namespace,
                settings=settings,
            )
            receipt = VaspNebContinuationSubmissionPreparer(store=store).prepare(
                approval_ref=approval_ref,
                resolved_submission=resolved,
            )
            issued_locator = _canonical_source_locator(receipt.submission_locator)
            _require_within(issued_locator, project_root, "VASP continuation submission locator")
            if issued_locator != source:
                raise VaspNebContinuationSubmissionError(
                    "continuation_submission_locator_binding_mismatch"
                )
            matches.append(receipt)
        except (VaspNebContinuationSubmissionError, VaspSubmissionBootstrapError) as exc:
            failures.append(str(exc))
        except (
            EvidenceInvalidError,
            EvidenceNotFoundError,
            EvidenceUntrustedError,
            OSError,
            ValueError,
        ):
            failures.append("continuation_submission_project_authority_invalid")
    if len(matches) > 1:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_ambiguous")
    if matches:
        return matches[0]
    blocker = failures[0] if failures else "continuation_submission_project_authority_missing"
    raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_preparation_blocked:{blocker}")


def issue_vasp_neb_continuation_submission(
    *,
    submission_locator: str,
    preparation_ref: DomainRef,
) -> VaspNebContinuationSubmissionReceipt:
    """Issue a local canonical-submit reference from one signed preparation."""

    if preparation_ref.ref_type != "vasp_neb_continuation_submission_preparation":
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_preparation_ref_invalid")
    source = _canonical_source_locator(submission_locator)
    review_settings, review_identity = _load_structure_review_runtime()
    candidates = tuple(
        candidate
        for candidate in (source, *source.parents)
        if (
            candidate / ".chem-compute" / "structure-review" / "metadata" / "authority.sqlite3"
        ).is_file()
    )
    if not candidates:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_missing")
    matches: list[VaspNebContinuationSubmissionReceipt] = []
    failures: list[str] = []
    for project_root in candidates:
        try:
            store = structure_review_factory.build_structure_review_store(
                review_settings,
                review_identity,
                project_root=project_root,
            )
            receipt = VaspNebContinuationSubmissionIssuer(store=store).issue(preparation_ref)
            issued_locator = _canonical_source_locator(receipt.submission_locator)
            _require_within(issued_locator, project_root, "VASP continuation submission locator")
            if issued_locator != source:
                raise VaspNebContinuationSubmissionError(
                    "continuation_submission_locator_binding_mismatch"
                )
            matches.append(receipt)
        except VaspNebContinuationSubmissionError as exc:
            failures.append(str(exc))
        except (
            EvidenceInvalidError,
            EvidenceNotFoundError,
            EvidenceUntrustedError,
            OSError,
            ValueError,
        ):
            failures.append("continuation_submission_project_authority_invalid")
    if len(matches) > 1:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_ambiguous")
    if matches:
        return matches[0]
    blocker = failures[0] if failures else "continuation_submission_project_authority_missing"
    raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_submission_blocked:{blocker}")


def _resolve_neb_continuation_approval(
    store: object,
    approval_ref: DomainRef,
) -> VaspNebExecutionInputApprovalV1:
    try:
        evidence = store.resolve(  # type: ignore[attr-defined]
            approval_ref,
            "vasp_neb_execution_input_approval",
            _EVIDENCE_SCHEMA_VERSION,
        )
        approval = VaspNebExecutionInputApprovalV1.model_validate(
            evidence.content.model_dump(mode="python")
        )
    except Exception as exc:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_approval_invalid") from exc
    if approval.ref() != approval_ref:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_approval_ref_mismatch")
    return approval


def _resolve_neb_continuation_authorization(
    *,
    authorization_ticket_path: str,
    ticket_root: str | None,
    settings: VaspSubmissionRuntimeSettings,
    project_root: Path,
    approval: VaspNebExecutionInputApprovalV1,
) -> tuple[ComputeAuthorization, str]:
    arguments: dict[str, object] = {"ticket_path": authorization_ticket_path}
    if ticket_root:
        arguments["ticket_root"] = ticket_root
    try:
        _ticket_path, _root, _policy_id, ticket = resolve_bound_ticket(arguments)
    except Exception as exc:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_root_invalid") from exc
    if not isinstance(ticket, Mapping):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_invalid")
    if ticket.get("schema_version") != _REAL_COMPUTE_AUTHORIZATION_SCHEMA_VERSION:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_schema_invalid")
    if str(ticket.get("status") or "") != "authorized":
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_not_authorized")

    now = datetime.now(UTC)
    created_at = _ticket_timestamp(ticket, "created_at")
    expires_at = _ticket_timestamp(ticket, "expires_at")
    if created_at > now:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_not_yet_valid")
    if expires_at <= now:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_expired")
    if _ticket_required_text(ticket, "source_commit") != settings.source_commit:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_source_mismatch")
    if _ticket_required_text(ticket, "input_manifest_sha256").lower() != (
        approval.expected_manifest.content_sha256
    ):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_manifest_mismatch")
    try:
        ticket_project_root = Path(_ticket_required_text(ticket, "project_root")).resolve(
            strict=True
        )
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_project_invalid") from exc
    if ticket_project_root != project_root.resolve(strict=True):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_project_mismatch")

    target = _ticket_required_text(ticket, "target")
    runner_profile = _ticket_required_text(ticket, "runner_profile")
    if target != settings.transport_profile.ssh_target:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_target_mismatch")
    if runner_profile != settings.transport_profile.profile_id:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_runner_mismatch")
    allowed_actions = _ticket_text_list(ticket, "allowed_actions")
    if not {"run.stage", "run.submit"}.issubset(allowed_actions):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_action_not_allowed")
    allowed_commands = _ticket_text_list(ticket, "allowed_commands")
    if "sbatch submit.sh" not in {" ".join(value.split()) for value in allowed_commands}:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_command_not_allowed")

    remote_namespace = _ticket_remote_namespace(
        _ticket_required_text(ticket, "remote_workdir"),
        settings.transport_profile.remote_root,
    )
    authorization_id = _ticket_required_text(ticket, "authorization_id")
    approval_decision_ref = _ticket_required_text(ticket, "approval_decision_ref")
    max_nodes = _ticket_positive_int(ticket, "max_nodes")
    max_cpus = _ticket_positive_int(ticket, "max_cpus")
    max_storage_gb = _ticket_max_remote_storage_gb(ticket)
    authorization = ComputeAuthorization(
        authorization_id=authorization_id,
        operator=_ticket_required_text(ticket, "operator"),
        purpose=_ticket_required_text(ticket, "purpose"),
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=[runner_profile],
        max_walltime_minutes=_ticket_walltime_minutes(ticket),
        expires_at=expires_at,
        allowed_commands=["sbatch submit.sh"],
        max_nodes=max_nodes,
        max_cpus=max_cpus,
        max_gpus=0,
        max_storage_gb=max_storage_gb,
        stop_conditions=_ticket_stop_conditions(ticket),
        authorization_ticket_ref=authorization_id,
        approval_decision_ref=approval_decision_ref,
        side_effect_level="P5",
        allowed_actions=sorted(allowed_actions),
        target_environment=target,
    )
    return authorization, remote_namespace


def _build_neb_continuation_resolved_submission(
    *,
    source: Path,
    approval: VaspNebExecutionInputApprovalV1,
    authorization: ComputeAuthorization,
    remote_namespace: str,
    settings: VaspSubmissionRuntimeSettings,
) -> VaspResolvedSubmission:
    manifest = approval.expected_manifest
    source_ref = approval.input_evidence.input_set_ref
    identity_seed = _json_sha256(
        {
            "approval_sha256": approval.content_sha256,
            "authorization_id": authorization.authorization_id,
            "remote_namespace": remote_namespace,
        }
    )
    task_key = f"neb-continuation.{identity_seed[:24]}"
    requirement = ProductionIsolationRequirementV1(
        verifier_ref=settings.production_isolation_verifier_ref,
        authority_ref=settings.production_isolation_authority_ref,
        enforcement_profile_ref=(
            settings.production_isolation_trust_profile.enforcement_profile_ref
        ),
        service_identity=(
            "vasp-submission-service:" + settings.production_isolation_trust_profile.key_id
        ),
        caller_identity="mcp-continuation-authority:" + authorization.authorization_id,
        scheduler_identity="slurm-runner:" + settings.transport_profile.profile_id,
    )
    execution_package = ExecutionPackage(
        execution_package_id="vasp-neb-continuation-execution." + identity_seed,
        mission_ref=DomainRef(
            ref_id="vasp-neb-continuation-mission." + identity_seed,
            ref_type="mission",
        ),
        task_graph_ref=DomainRef(
            ref_id="vasp-neb-continuation-task-graph." + identity_seed,
            ref_type="task_graph",
        ),
        node_ref=approval.task_ref,
        capability_ref=DomainRef(
            ref_id="capability.vasp.submission_control_v3",
            ref_type="capability",
        ),
        engine_or_provider_ref=DomainRef(
            ref_id="vasp.default",
            ref_type="engine_plugin",
        ),
        authorization_ticket_ref=authorization.ref(),
        materialized_input_refs=[source_ref],
        runner_profile_ref=settings.transport_profile.profile_id,
        command_or_submission_descriptor="sbatch submit.sh",
        expected_artifact_roles=[ArtifactRole.LOG],
        collect_policy="collect_vasp_neb_outputs",
        failure_policy="fail_closed",
    )
    input_bundle = MaterializedInputBundle(
        task_id=task_key,
        workdir=source,
        file_manifest=[
            MaterializedInputFile(
                relative_path=binding.label,
                role="vasp_neb_continuation_input",
                description="Signed NEB continuation input.",
                write_mode="already_materialized",
            )
            for binding in manifest.files
        ],
    )
    return VaspResolvedSubmission(
        request_locator=str(source),
        request_ref=source_ref,
        source_locator=source,
        source_ref=source_ref,
        campaign_id="neb-continuation." + identity_seed[:24],
        task_key=task_key,
        purpose=authorization.purpose,
        task_family="neb",
        neb_input_approval=approval,
        expected_local_manifest=manifest,
        authorization=authorization,
        runner_profile_ref=settings.transport_profile.profile_id,
        ticket_runner_profile_ref=settings.transport_profile.profile_id,
        remote_namespace=remote_namespace,
        fencing_token=1,
        highest_fencing_token=1,
        parent_ready=True,
        active_duplicate=False,
        requested_cpus=authorization.max_cpus,
        budget_cpus=authorization.max_cpus,
        authority_fresh=True,
        runtime_fresh=True,
        profile_fresh=True,
        production_isolation_requirement=requirement,
        execution_package=execution_package,
        input_bundle=input_bundle,
    )


def _ticket_required_text(ticket: Mapping[str, object], field: str) -> str:
    value = str(ticket.get(field) or "").strip()
    if not value:
        raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_ticket_{field}_missing")
    return value


def _ticket_text_list(ticket: Mapping[str, object], field: str) -> set[str]:
    values = ticket.get(field)
    if not isinstance(values, list) or not values:
        raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_ticket_{field}_missing")
    return {str(value).strip() for value in values if str(value).strip()}


def _ticket_timestamp(ticket: Mapping[str, object], field: str) -> datetime:
    value = _ticket_required_text(ticket, field)
    try:
        return _utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError as exc:
        raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_ticket_{field}_invalid") from exc


def _ticket_positive_int(ticket: Mapping[str, object], field: str) -> int:
    try:
        value = int(ticket.get(field))
    except (TypeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_ticket_{field}_invalid") from exc
    if value < 1:
        raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_ticket_{field}_invalid")
    return value


def _ticket_walltime_minutes(ticket: Mapping[str, object]) -> int:
    budget = _ticket_required_text(ticket, "walltime_budget")
    match = re.search(r"(?:^|\s)max_walltime=(\d{2}):(\d{2}):(\d{2})(?:;|\s|$)", budget)
    if match is None:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_walltime_invalid")
    hours, minutes, seconds = (int(value) for value in match.groups())
    total_seconds = hours * 3600 + minutes * 60 + seconds
    if total_seconds < 1:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_walltime_invalid")
    return max(1, (total_seconds + 59) // 60)


def _ticket_max_remote_storage_gb(ticket: Mapping[str, object]) -> float:
    budget = _ticket_required_text(ticket, "resource_budget")
    match = re.search(r"(?:^|\s)max_remote_storage=(\d+)(?:\s|$)", budget)
    if match is None or int(match.group(1)) < 1:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_storage_invalid")
    return int(match.group(1)) / (1024**3)


def _ticket_stop_conditions(ticket: Mapping[str, object]) -> list[str]:
    values = ticket.get("stop_conditions")
    if isinstance(values, list):
        result = [str(value).strip() for value in values if str(value).strip()]
        if result:
            return result
    return [_ticket_required_text(ticket, "stop_condition")]


def _ticket_remote_namespace(remote_workdir: str, remote_root: str) -> str:
    workdir = PurePosixPath(remote_workdir)
    root = PurePosixPath(remote_root)
    if (
        not workdir.is_absolute()
        or not root.is_absolute()
        or "\\" in remote_workdir
        or "\\" in remote_root
    ):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_remote_path_invalid")
    try:
        relative = workdir.relative_to(root)
    except ValueError as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_neb_continuation_ticket_remote_path_mismatch"
        ) from exc
    if not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_remote_path_invalid")
    return relative.as_posix()


def _load_structure_review_runtime() -> tuple[
    structure_review_factory.StructureReviewRuntimeSettings,
    Ed25519SigningIdentity,
]:
    settings, identity = _load_structure_review_runtime_for_read()
    structure_review_factory.validate_installed_runtime(settings)
    return settings, identity


def _load_structure_review_runtime_for_read() -> tuple[
    structure_review_factory.StructureReviewRuntimeSettings,
    Ed25519SigningIdentity,
]:
    config_path = Path(
        os.environ.get(
            structure_review_factory.CONFIG_PATH_ENV,
            str(structure_review_factory.DEFAULT_CONFIG_PATH),
        )
    )
    identity_path = Path(
        os.environ.get(
            structure_review_factory.IDENTITY_PATH_ENV,
            str(structure_review_factory.DEFAULT_IDENTITY_PATH),
        )
    )
    try:
        identity = Ed25519SigningIdentity.load(
            identity_path,
            protector=WindowsDpapiProtector(),
        )
    except Exception as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_configuration_identity_unavailable"
        ) from exc
    document = structure_review_factory.load_signed_runtime_config(config_path, identity)
    return document.settings, identity


def _validate_materialized_runtime(
    settings: VaspSubmissionRuntimeSettings,
    *,
    review_settings: structure_review_factory.StructureReviewRuntimeSettings,
    recorded_at: datetime,
) -> None:
    """Validate retained signed configuration at the signed evidence time."""
    original_time = _utc(recorded_at)
    if original_time > datetime.now(UTC):
        raise VaspSubmissionBootstrapError("vasp_materialized_source_time_in_future")
    if any(
        original_time < _utc(config.issued_at) or original_time > _utc(config.valid_until)
        for config in (settings, review_settings)
    ):
        raise VaspSubmissionBootstrapError("vasp_materialized_source_config_time_mismatch")
    ticket = review_settings.authorization_ticket
    if original_time >= _utc(ticket.expires_at):
        raise VaspSubmissionBootstrapError("vasp_materialized_source_review_time_mismatch")
    config_path = settings.structure_review_runtime_config_path
    configured_path = Path(
        os.environ.get(
            structure_review_factory.CONFIG_PATH_ENV,
            str(structure_review_factory.DEFAULT_CONFIG_PATH),
        )
    )
    assert_no_reparse_path(Path(config_path.anchor), config_path)
    if config_path.resolve(strict=True) != configured_path.resolve(strict=True):
        raise VaspSubmissionBootstrapError("vasp_submission_structure_runtime_mismatch")
    if (
        sha256(config_path.read_bytes()).hexdigest()
        != settings.structure_review_runtime_config_sha256
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_dependency_drift")
    if settings.installation_root != review_settings.installation_root:
        raise VaspSubmissionBootstrapError("vasp_submission_installation_root_mismatch")


def _resolve_project_submission_authority(
    request: VaspSubmissionLocatorRequest,
    *,
    review_settings: structure_review_factory.StructureReviewRuntimeSettings,
    review_identity: Ed25519SigningIdentity,
) -> _ProjectSubmissionAuthority:
    source = _canonical_source_locator(request.submission_locator)
    candidates = tuple(
        candidate
        for candidate in (source, *source.parents)
        if (
            candidate / ".chem-compute" / "structure-review" / "metadata" / "authority.sqlite3"
        ).is_file()
    )
    if not candidates:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_missing")
    matches: list[_ProjectSubmissionAuthority] = []
    invalid_authority = False
    for project_root in candidates:
        store = structure_review_factory.build_structure_review_store(
            review_settings,
            review_identity,
            project_root=project_root,
        )
        resolver = _SignedStoreVaspSubmissionResolver(
            store=store,
            project_root=project_root,
        )
        try:
            resolved = resolver.resolve(request)
            resolved_ref = store.resolve_vasp_submission_ref(
                request_locator=str(source),
                request_ref=request.submission_ref,
            )
        except EvidenceNotFoundError:
            continue
        except (EvidenceInvalidError, EvidenceUntrustedError, sqlite3.Error, ValueError):
            invalid_authority = True
            continue
        matches.append(
            _ProjectSubmissionAuthority(
                project_root=project_root,
                store=store,
                resolver=resolver,
                resolved_ref=resolved_ref,
                resolved=resolved,
            )
        )
    if len(matches) > 1:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_ambiguous")
    if not matches:
        blocker = (
            "vasp_submission_project_authority_invalid"
            if invalid_authority
            else "vasp_submission_record_missing"
        )
        raise VaspSubmissionBootstrapError(blocker)
    return matches[0]


def _load_production_identity(
    settings: VaspSubmissionRuntimeSettings,
) -> Ed25519ProductionIsolationSigningIdentity:
    try:
        identity = Ed25519ProductionIsolationSigningIdentity.load(
            settings.production_identity_path,
            expected_authority_ref=settings.production_isolation_authority_ref,
            protector=WindowsDpapiProtector(
                description="Chem Compute VASP production isolation identity"
            ),
        )
    except Exception as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_production_identity_unavailable"
        ) from exc
    if identity.identity_record_sha256 != settings.production_identity_record_sha256:
        raise VaspSubmissionBootstrapError("vasp_submission_production_identity_drift")
    return identity


def _load_object_store_secret_resolver(
    settings: VaspSubmissionRuntimeSettings,
) -> Callable[[SecretRef], str | None]:
    return load_protected_s3_service_credentials(
        settings.object_store_credentials_path,
        profile=settings.object_store_profile,
        expected_file_sha256=settings.object_store_credentials_file_sha256,
        expected_policy_sha256=settings.object_store_service_policy_sha256,
        protector=WindowsDpapiProtector(
            description="Chem Compute VASP object store service credentials"
        ),
    )


def _validate_installed_runtime(
    settings: VaspSubmissionRuntimeSettings,
    *,
    review_settings: structure_review_factory.StructureReviewRuntimeSettings,
) -> None:
    now = datetime.now(UTC)
    if now < _utc(settings.issued_at) or now > _utc(settings.valid_until):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_config_stale")
    required_files = (
        settings.install_manifest_path,
        settings.main_python_executable,
        settings.structure_review_runtime_config_path,
        settings.production_identity_path,
        settings.object_store_credentials_path,
        Path(settings.transport_profile.ssh_executable),
        settings.scp_executable,
    )
    if not settings.installation_root.is_dir() or any(
        not path.is_file() for path in required_files
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_dependency_missing")
    hashes = (
        (settings.install_manifest_path, settings.install_manifest_sha256),
        (
            settings.structure_review_runtime_config_path,
            settings.structure_review_runtime_config_sha256,
        ),
        (
            settings.object_store_credentials_path,
            settings.object_store_credentials_file_sha256,
        ),
    )
    if any(sha256(path.read_bytes()).hexdigest() != expected for path, expected in hashes):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_dependency_drift")
    if settings.structure_review_runtime_config_path.resolve(strict=True) != Path(
        os.environ.get(
            structure_review_factory.CONFIG_PATH_ENV,
            str(structure_review_factory.DEFAULT_CONFIG_PATH),
        )
    ).resolve(strict=True):
        raise VaspSubmissionBootstrapError("vasp_submission_structure_runtime_mismatch")
    if settings.installation_root != review_settings.installation_root:
        raise VaspSubmissionBootstrapError("vasp_submission_installation_root_mismatch")


def _validate_submission_bindings(
    *,
    settings: VaspSubmissionRuntimeSettings,
    resolved: VaspResolvedSubmission,
    staged_manifest: SubmissionInputManifest,
    production_identity: Ed25519ProductionIsolationSigningIdentity,
) -> None:
    requirement = resolved.production_isolation_requirement
    trust = settings.production_isolation_trust_profile
    bindings = (
        settings.transport_profile.profile_id == resolved.runner_profile_ref,
        _request_object_store_namespace_policy(settings, resolved).namespace_id
        == f"vasp-{resolved.expected_local_manifest.content_sha256}",
        requirement is not None,
        requirement is not None
        and requirement.verifier_ref == settings.production_isolation_verifier_ref,
        requirement is not None
        and requirement.authority_ref == settings.production_isolation_authority_ref,
        requirement is not None
        and requirement.enforcement_profile_ref == trust.enforcement_profile_ref,
        trust.authority_ref == production_identity.authority_ref,
        trust.key_id == production_identity.key_id,
        trust.public_key_sha256 == production_identity.public_key_sha256,
        settings.job_start_verifier_ref.ref_type == "job_start_manifest_verifier",
        staged_manifest.namespace == resolved.remote_namespace,
    )
    if not all(bindings):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_binding_mismatch")


def _validate_runtime_paths(settings: VaspSubmissionRuntimeSettings) -> None:
    root = settings.installation_root
    paths = (
        root,
        settings.install_manifest_path,
        settings.main_python_executable,
        settings.structure_review_runtime_config_path,
        settings.production_identity_path,
        settings.object_store_credentials_path,
        Path(settings.transport_profile.ssh_executable),
        settings.scp_executable,
    )
    if any(not path.is_absolute() for path in paths):
        raise ValueError("VASP submission runtime paths must be absolute")
    for path in (
        settings.install_manifest_path,
        settings.structure_review_runtime_config_path,
        settings.production_identity_path,
        settings.object_store_credentials_path,
    ):
        _require_within(path.resolve(strict=False), root.resolve(strict=False), "runtime path")
    if settings.scp_executable.name.casefold() not in {"scp", "scp.exe"}:
        raise ValueError("VASP submission runtime requires OpenSSH scp")


def _validate_runtime_authority(settings: VaspSubmissionRuntimeSettings) -> None:
    profile = settings.object_store_profile
    namespace = settings.object_store_namespace_policy
    ticket = settings.object_store_authorization_ticket
    trust = settings.production_isolation_trust_profile
    if (
        profile.backend is not ObjectStoreBackend.S3
        or profile.authorization_ref != ticket.authorization_ticket_id
        or ticket.side_effect_level is not SideEffectLevel.P4
        or profile.profile_id not in ticket.runner_profile_refs
        or profile.target_environment != ticket.target_environment
        or not {"object_store.write", "object_store.read"}.issubset(ticket.allowed_actions)
        or namespace.allowed_prefixes != ("inputs/",)
        or namespace.overwrite_allowed
        or re.fullmatch(r"vasp-[0-9a-f]{64}", namespace.namespace_id) is None
        or trust.authority_ref != settings.production_isolation_authority_ref
        or trust.key_id != f"ed25519.{trust.public_key_sha256}"
        or settings.production_isolation_verifier_ref.ref_type != "production_isolation_verifier"
        or settings.job_start_verifier_ref.ref_type != "job_start_manifest_verifier"
        or settings.attestation_validity_seconds > trust.max_validity_seconds
    ):
        raise ValueError("VASP submission runtime authority binding mismatch")


def _validate_credential_record_bindings(
    record: ProtectedS3ServiceCredentialRecord,
    *,
    profile: ObjectStoreProfile,
    expected_policy_sha256: str,
) -> None:
    access_ref = profile.access_key_secret_ref
    secret_ref = profile.secret_key_secret_ref
    session_ref = profile.session_token_secret_ref
    if access_ref is None or secret_ref is None:
        raise ValueError("S3 profile is missing credential refs")
    expected = (
        record.profile_sha256 == _json_sha256(profile.model_dump(mode="json")),
        record.policy_sha256 == expected_policy_sha256.lower(),
        record.access_key_secret_id == access_ref.secret_id,
        record.access_key_env_var == access_ref.env_var,
        record.secret_key_secret_id == secret_ref.secret_id,
        record.secret_key_env_var == secret_ref.env_var,
        record.session_token_secret_id == (session_ref.secret_id if session_ref else None),
        record.session_token_env_var == (session_ref.env_var if session_ref else None),
    )
    if not all(expected):
        raise ValueError("S3 credential record binding mismatch")


def _request_object_store_namespace_policy(
    settings: VaspSubmissionRuntimeSettings,
    resolved: VaspResolvedSubmission,
) -> ObjectStoreNamespacePolicy:
    template = settings.object_store_namespace_policy
    return ObjectStoreNamespacePolicy(
        namespace_id=f"vasp-{resolved.expected_local_manifest.content_sha256}",
        allowed_prefixes=template.allowed_prefixes,
        max_object_bytes=template.max_object_bytes,
        overwrite_allowed=template.overwrite_allowed,
    )


def _staged_manifest(
    local_manifest: SubmissionInputManifest,
    *,
    namespace: str,
) -> SubmissionInputManifest:
    return SubmissionInputManifest.issue(
        namespace=namespace,
        files=local_manifest.files,
        structure_sha256=local_manifest.structure_sha256,
        script_sha256=local_manifest.script_sha256,
        restart_sha256=local_manifest.restart_sha256,
    )


def _canonical_source_locator(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or path.is_symlink():
        raise VaspSubmissionBootstrapError("vasp_submission_locator_invalid")
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_locator_invalid") from exc
    if not resolved.is_dir():
        raise VaspSubmissionBootstrapError("vasp_submission_locator_invalid")
    return resolved


def _runtime_profile_index_path(project_root: Path) -> Path:
    root = Path(project_root)
    if not root.is_absolute():
        raise ValueError("runtime profile project root must be absolute")
    _reject_reparse_components(root, "runtime profile project root")
    canonical_root = root.resolve(strict=False)
    _reject_reparse_components(canonical_root, "runtime profile project root")
    target = canonical_root / RUNTIME_PROFILE_INDEX_FILENAME
    _validate_runtime_profile_index_candidate(target)
    return target


def _runtime_profile_catalog_path(project_root: Path) -> Path:
    root = Path(project_root)
    if not root.is_absolute():
        raise ValueError("runtime profile project root must be absolute")
    _reject_reparse_components(root, "runtime profile project root")
    canonical_root = root.resolve(strict=False)
    _reject_reparse_components(canonical_root, "runtime profile project root")
    target = canonical_root / RUNTIME_PROFILE_CATALOG_FILENAME
    _validate_runtime_profile_catalog_candidate(target)
    return target


@contextmanager
def _runtime_profile_catalog_lock(path: Path) -> Iterator[None]:
    lock_path = Path(path).with_name(f".{Path(path).name}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    _reject_reparse_components(lock_path, "runtime profile catalog lock")
    deadline = time.monotonic() + _RUNTIME_PROFILE_CATALOG_LOCK_TIMEOUT_SECONDS
    _ensure_runtime_profile_catalog_lock_file(lock_path, deadline=deadline)
    while True:
        try:
            descriptor = os.open(lock_path, os.O_RDWR)
            break
        except PermissionError as exc:
            if time.monotonic() >= deadline:
                raise VaspSubmissionBootstrapError(
                    "vasp_submission_runtime_profile_catalog_lock_timeout"
                ) from exc
            time.sleep(0.01)
    acquired = False
    try:
        os.lseek(descriptor, 0, os.SEEK_SET)
        if os.name == "nt":
            import msvcrt

            while True:
                try:
                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise VaspSubmissionBootstrapError(
                            "vasp_submission_runtime_profile_catalog_lock_timeout"
                        ) from exc
                    time.sleep(0.01)
        else:
            import fcntl

            while True:
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise VaspSubmissionBootstrapError(
                            "vasp_submission_runtime_profile_catalog_lock_timeout"
                        ) from exc
                    time.sleep(0.01)
        acquired = True
        yield
    finally:
        if acquired:
            try:
                if os.name == "nt":
                    import msvcrt

                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(descriptor, fcntl.LOCK_UN)
            finally:
                os.close(descriptor)
        else:
            os.close(descriptor)


def _ensure_runtime_profile_catalog_lock_file(lock_path: Path, *, deadline: float) -> None:
    """Publish a one-byte lock file before any process attempts to lock it."""

    with _RUNTIME_PROFILE_CATALOG_INITIALIZATION_LOCK:
        while True:
            try:
                descriptor = os.open(
                    lock_path,
                    os.O_RDWR | os.O_CREAT | os.O_EXCL,
                    0o600,
                )
            except FileExistsError:
                try:
                    descriptor = os.open(lock_path, os.O_RDWR)
                except PermissionError as exc:
                    if time.monotonic() >= deadline:
                        raise VaspSubmissionBootstrapError(
                            "vasp_submission_runtime_profile_catalog_lock_timeout"
                        ) from exc
                    time.sleep(0.01)
                    continue
                try:
                    if os.fstat(descriptor).st_size > 0:
                        return
                finally:
                    os.close(descriptor)
                if time.monotonic() >= deadline:
                    raise VaspSubmissionBootstrapError(
                        "vasp_submission_runtime_profile_catalog_lock_timeout"
                    ) from None
                time.sleep(0.01)
                continue
            try:
                os.write(descriptor, b"\0")
                os.fsync(descriptor)
                return
            except Exception:
                os.close(descriptor)
                descriptor = -1
                lock_path.unlink(missing_ok=True)
                raise
            finally:
                if descriptor >= 0:
                    os.close(descriptor)


def _validate_runtime_profile_index_candidate(path: Path) -> None:
    candidate = Path(path)
    if not candidate.is_absolute():
        raise ValueError("runtime profile index path must be absolute")
    expected_parts = tuple(part.casefold() for part in Path(RUNTIME_PROFILE_INDEX_FILENAME).parts)
    candidate_parts = tuple(part.casefold() for part in candidate.parts[-len(expected_parts) :])
    if candidate_parts != expected_parts:
        raise ValueError("runtime profile index path is outside the fixed project location")
    resolved = candidate.resolve(strict=False)
    if os.path.normcase(str(resolved)) != os.path.normcase(str(candidate)):
        raise ValueError("runtime profile index path must be canonical")


def _validate_runtime_profile_catalog_candidate(path: Path) -> None:
    candidate = Path(path)
    if not candidate.is_absolute():
        raise ValueError("runtime profile catalog path must be absolute")
    expected_parts = tuple(part.casefold() for part in Path(RUNTIME_PROFILE_CATALOG_FILENAME).parts)
    candidate_parts = tuple(part.casefold() for part in candidate.parts[-len(expected_parts) :])
    if candidate_parts != expected_parts:
        raise ValueError("runtime profile catalog path is outside the fixed project location")
    resolved = candidate.resolve(strict=False)
    if os.path.normcase(str(resolved)) != os.path.normcase(str(candidate)):
        raise ValueError("runtime profile catalog path must be canonical")


def _path_comparison_key(path: Path) -> str:
    """Normalize Windows extended-length paths for identity comparisons."""

    value = os.path.normcase(os.path.normpath(str(Path(path).resolve(strict=False))))
    if value.startswith("\\\\?\\UNC\\"):
        return "\\\\" + value[8:]
    if value.startswith("\\\\?\\"):
        return value[4:]
    return value


def _validate_runtime_profile_index_path(path: Path, *, expected: Path) -> None:
    candidate = Path(path)
    _validate_runtime_profile_index_candidate(candidate)
    _reject_reparse_components(candidate, "runtime profile index")
    if _path_comparison_key(candidate) != _path_comparison_key(Path(expected)):
        raise ValueError("runtime profile index path does not match project root")


def _validate_runtime_profile_catalog_path(path: Path, *, expected: Path) -> None:
    candidate = Path(path)
    _validate_runtime_profile_catalog_candidate(candidate)
    _reject_reparse_components(candidate, "runtime profile catalog")
    if _path_comparison_key(candidate) != _path_comparison_key(Path(expected)):
        raise ValueError("runtime profile catalog path does not match project root")


def _validate_profile_collection(
    profiles: tuple[VaspSubmissionRuntimeProfile, ...],
    project_root: Path,
) -> None:
    if not profiles:
        raise ValueError("VASP submission runtime profile catalog must not be empty")
    request_ids: set[str] = set()
    submission_refs: set[tuple[str, str]] = set()
    resolved_submission_refs: set[tuple[str, str]] = set()
    campaign_tasks: set[tuple[str, str]] = set()
    remote_namespaces: set[str] = set()
    object_namespaces: set[str] = set()
    root = project_root.resolve(strict=False)
    for profile in profiles:
        if profile.project_root.resolve(strict=False) != root:
            raise ValueError("runtime profile project roots must match catalog root")
        if profile.request_id in request_ids:
            raise ValueError("request IDs must be unique")
        request_ids.add(profile.request_id)
        submission_ref = (profile.submission_ref.ref_type, profile.submission_ref.ref_id)
        if submission_ref in submission_refs:
            raise ValueError("submission refs must be unique")
        submission_refs.add(submission_ref)
        resolved_ref = (
            profile.resolved_submission_ref.ref_type,
            profile.resolved_submission_ref.ref_id,
        )
        if resolved_ref in resolved_submission_refs:
            raise ValueError("resolved submission refs must be unique")
        resolved_submission_refs.add(resolved_ref)
        campaign_task = (profile.campaign_id, profile.task_key)
        if campaign_task in campaign_tasks:
            raise ValueError("campaign/task bindings must be unique")
        campaign_tasks.add(campaign_task)
        if profile.remote_namespace in remote_namespaces:
            raise ValueError("remote namespaces must be unique")
        remote_namespaces.add(profile.remote_namespace)
        if profile.object_namespace in object_namespaces:
            raise ValueError("object namespaces must be unique")
        object_namespaces.add(profile.object_namespace)


def _reject_reparse_components(path: Path, label: str) -> None:
    candidate = Path(path)
    if not candidate.is_absolute():
        raise ValueError(f"{label} path must be absolute")
    components: list[Path] = []
    cursor = candidate
    while True:
        components.append(cursor)
        parent = cursor.parent
        if parent == cursor:
            break
        cursor = parent
    for component in reversed(components):
        try:
            metadata = os.lstat(component)
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise ValueError(f"{label} path could not be inspected") from exc
        if stat.S_ISLNK(metadata.st_mode) or bool(
            getattr(metadata, "st_file_attributes", 0) & 0x0400
        ):
            raise ValueError(f"{label} must not contain a symlink or reparse point")


def _validate_remote_namespace(value: str) -> None:
    path = PurePosixPath(value)
    if path.is_absolute() or "\\" in value or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("VASP submission remote namespace must be relative and bounded")


def _require_within(path: Path, root: Path, label: str) -> None:
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"{label} escapes its authority root") from exc


def _settings_bytes(settings: VaspSubmissionRuntimeSettings) -> bytes:
    return _canonical_json_bytes(settings.model_dump(mode="json"))


def _canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        _json_safe(value),
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _json_safe(value: object) -> object:
    if isinstance(value, BaseModel):
        return _json_safe(value.model_dump(mode="python"))
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return _utc(value).isoformat().replace("+00:00", "Z")
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_safe(item) for item in value]
    return value


def _json_sha256(value: object) -> str:
    return sha256(_canonical_json_bytes(value)).hexdigest()


def _decode_base64(value: str, label: str) -> bytes:
    try:
        return base64.b64decode(value.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise ValueError(f"{label} is not valid base64") from exc


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("VASP submission runtime timestamps must be timezone-aware")
    return value.astimezone(UTC)


__all__ = [
    "CONFIG_PATH_ENV",
    "DEFAULT_CONFIG_PATH",
    "RUNTIME_PROFILE_CATALOG_FILENAME",
    "RUNTIME_PROFILE_INDEX_FILENAME",
    "ProtectedS3ServiceCredentialRecord",
    "SignedVaspSubmissionRuntimeConfig",
    "SignedVaspSubmissionRuntimeProfileCatalog",
    "SignedVaspSubmissionRuntimeProfileIndex",
    "SignedVaspSubmissionRuntimeProfileRecord",
    "VaspSubmissionBootstrapError",
    "VaspSubmissionRuntimeProfile",
    "VaspSubmissionRuntimeSettings",
    "append_signed_runtime_profile",
    "build_vasp_submission_service",
    "issue_protected_s3_service_credentials",
    "issue_signed_runtime_config",
    "issue_signed_runtime_profile_index",
    "issue_signed_runtime_profile_record",
    "issue_vasp_submission_runtime_profile",
    "load_protected_s3_service_credentials",
    "load_signed_runtime_config",
    "load_signed_runtime_profile_catalog",
    "load_signed_runtime_profile_index",
    "select_vasp_submission_runtime_profile",
    "write_protected_s3_service_credentials",
    "write_signed_runtime_config",
    "write_signed_runtime_profile_index",
]
