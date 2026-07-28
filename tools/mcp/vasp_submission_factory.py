from __future__ import annotations

import base64
import binascii
import json
import os
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Literal, Self

from chem_compute_core.contracts import SecretRef
from chem_compute_ops.structure_review_store import (
    Ed25519SigningIdentity,
    PrivateKeyProtector,
    WindowsDpapiProtector,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from chem_compute_core import (
    AuthorizationTicketModel,
    DomainRef,
    EvidenceInvalidError,
    EvidenceNotFoundError,
    EvidenceUntrustedError,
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
    OpenSshRemoteCommandExecutor,
    OpenSshScpUploader,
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
except ImportError:  # Installed MCP imports this module from its runtime root.
    import structure_review_factory  # type: ignore[no-redef]

_SETTINGS_VERSION = "chem_compute_mcp.vasp_submission_runtime_settings.v1"
_SIGNED_CONFIG_VERSION = "chem_compute_mcp.signed_vasp_submission_runtime_config.v1"
_CREDENTIAL_RECORD_VERSION = "chem_compute_mcp.protected_s3_service_credentials.v1"
_EVIDENCE_SCHEMA_VERSION = "1.0.0"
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
_DEFAULT_INSTALLATION_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_INSTALL_ROOT") or Path(__file__).resolve().parents[2]
).resolve()
DEFAULT_CONFIG_PATH = _DEFAULT_INSTALLATION_ROOT / "config" / "vasp-submission-runtime.json"
CONFIG_PATH_ENV = "CHEM_COMPUTE_VASP_SUBMISSION_CONFIG"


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
    remote_namespace: str = Field(min_length=1)
    object_store_profile: ObjectStoreProfile
    object_store_credentials_path: Path
    object_store_credentials_file_sha256: str = Field(pattern=_SHA256_PATTERN)
    object_store_service_policy_sha256: str = Field(pattern=_SHA256_PATTERN)
    object_store_namespace_policy: ObjectStoreNamespacePolicy
    object_store_authorization_ticket: AuthorizationTicketModel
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
        _validate_remote_namespace(self.remote_namespace)
        issued_at = _utc(self.issued_at)
        valid_until = _utc(self.valid_until)
        if valid_until <= issued_at:
            raise ValueError("VASP submission runtime validity window is empty")
        if valid_until > _utc(self.object_store_authorization_ticket.expires_at):
            raise ValueError("VASP submission runtime outlives object-store authorization")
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
    production_identity = _load_production_identity(settings)
    secret_resolver = _load_object_store_secret_resolver(settings)
    staged_manifest = _staged_manifest(
        resolved.expected_local_manifest,
        namespace=settings.remote_namespace,
    )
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
        namespace_policy=settings.object_store_namespace_policy,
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
                / PurePosixPath(settings.remote_namespace)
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
    runner = SshSlurmRunner(
        transport_profile=settings.transport_profile,
        executor=executor,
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
        state_store=SqliteDurableStateStore(database_path=state_root / "state.sqlite3"),
        job_start_verifier=job_start_verifier,
    )


def _load_structure_review_runtime() -> tuple[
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
    structure_review_factory.validate_installed_runtime(document.settings)
    return document.settings, identity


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
    expected_namespace_id = f"vasp-{resolved.expected_local_manifest.content_sha256}"
    bindings = (
        settings.transport_profile.profile_id == resolved.runner_profile_ref,
        settings.object_store_namespace_policy.namespace_id == expected_namespace_id,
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
        staged_manifest.namespace == settings.remote_namespace,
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
        value,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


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
    "ProtectedS3ServiceCredentialRecord",
    "SignedVaspSubmissionRuntimeConfig",
    "VaspSubmissionBootstrapError",
    "VaspSubmissionRuntimeSettings",
    "build_vasp_submission_service",
    "issue_protected_s3_service_credentials",
    "issue_signed_runtime_config",
    "load_protected_s3_service_credentials",
    "load_signed_runtime_config",
    "write_protected_s3_service_credentials",
    "write_signed_runtime_config",
]
