"""Stable signed runtime schemas and identity validation shared by submission and recovery."""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
import stat
from collections.abc import Mapping
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Literal, Self

from chem_compute_core.contracts import ComputeAuthorization
from chem_compute_ops.structure_review_store import Ed25519SigningIdentity
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core import (
    AuthorizationTicketModel,
    DomainRef,
    MetadataStoreBackend,
    MetadataStoreProfile,
    ObjectStoreBackend,
    ObjectStoreNamespacePolicy,
    ObjectStoreProfile,
    SideEffectLevel,
)
from chem_compute_ops import Ed25519ProductionIsolationTrustProfile, SshSlurmTransportProfile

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
        if (
            authority_ticket.resource_limits.get("max_storage_mb", 0)
            < authority_profile.max_storage_mb
        ):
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


def _authorization_sha256(authorization: ComputeAuthorization) -> str:
    return _json_sha256(authorization.model_dump(mode="json"))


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
