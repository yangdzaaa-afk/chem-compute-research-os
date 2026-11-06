"""Production staging over retained object storage and request-bound OpenSSH."""

from __future__ import annotations

import base64
import binascii
import fnmatch
import json
import os
import re
import subprocess
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Protocol, Self

from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.contracts import (
    ArtifactRole,
    ComputeAuthorization,
    DomainRef,
    RemoteExecutionBindingV1,
)
from chem_compute_core.object_store import (
    ObjectStoreNamespacePolicy,
    ObjectStoreReadRequest,
    ObjectStoreRetentionMode,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
)
from chem_compute_core.production_isolation import (
    ProductionIsolationAttestationClaimsV1,
    ProductionIsolationAttestationV1,
    ProductionIsolationBindingV1,
    ProductionIsolationRequirementV1,
    production_isolation_attestation_payload_bytes,
)
from chem_compute_core.submission_gate import (
    SubmissionHashBinding,
    SubmissionInputManifest,
    TrustedSubmissionReadback,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_ops.s3_artifact_store import S3ArtifactStoreAdapter
from chem_compute_ops.ssh_slurm_runner import (
    RemoteCommandExecutor,
    RemoteCommandResult,
    SshSlurmTransportProfile,
)

PRODUCTION_SUBMISSION_STAGING_CONTEXT_VERSION = (
    "chem_compute_ops.production_submission_staging_context.v1"
)
PRODUCTION_SUBMISSION_STAGING_ATTEMPT_VERSION = (
    "chem_compute_ops.production_submission_staging_attempt.v1"
)
PRODUCTION_SUBMISSION_STAGING_DESCRIPTOR_VERSION = (
    "chem_compute_ops.production_submission_staging_descriptor.v1"
)
_SHA256_PATTERN = "^[0-9a-f]{64}$"
_KEY_ID_PATTERN = "^ed25519\\.[0-9a-f]{64}$"
_SAFE_REMOTE_PATH = re.compile(r"/[A-Za-z0-9._/-]+")


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ProductionIsolationSigningIdentity(Protocol):
    key_id: str

    def sign(self, payload: bytes) -> str: ...

    def verify(self, payload: bytes, signature_b64: str) -> bool: ...


class RemoteFileUploader(Protocol):
    transport_profile: SshSlurmTransportProfile

    def upload_bytes(
        self,
        *,
        target: str,
        remote_workdir: str,
        relative_path: str,
        content: bytes,
        timeout_seconds: int,
    ) -> RemoteCommandResult: ...


class RetainedSubmissionObjectBindingV1(_FrozenModel):
    label: str = Field(min_length=1)
    object_key: str = Field(min_length=1)
    content_sha256: str = Field(pattern=_SHA256_PATTERN)
    object_uri: str = Field(min_length=1)
    manifest_uri: str = Field(min_length=1)
    manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    object_version_id: str = Field(min_length=1)
    manifest_version_id: str = Field(min_length=1)
    retain_until: datetime

    @model_validator(mode="after")
    def validate_binding(self) -> Self:
        _require_aware(self.retain_until, "retained object retain_until")
        _validate_relative_label(self.label)
        return self


class RetainedSubmissionObjectStorePort(Protocol):
    def retain(
        self,
        *,
        label: str,
        content: bytes,
        expected_sha256: str,
        retain_until: datetime,
    ) -> RetainedSubmissionObjectBindingV1: ...

    def read_exact(self, binding: RetainedSubmissionObjectBindingV1) -> bytes: ...


class ProductionSubmissionStagingContextV1(_FrozenModel):
    contract_version: str = PRODUCTION_SUBMISSION_STAGING_CONTEXT_VERSION
    request_id: str = Field(min_length=1)
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    source_locator: Path
    source_ref: DomainRef
    expected_local_manifest: SubmissionInputManifest
    expected_staged_manifest: SubmissionInputManifest
    authorization: ComputeAuthorization
    runner_profile_ref: str = Field(min_length=1)
    production_isolation_requirement: ProductionIsolationRequirementV1
    job_start_verifier_ref: DomainRef
    remote_workdir: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_context(self) -> Self:
        if self.contract_version != PRODUCTION_SUBMISSION_STAGING_CONTEXT_VERSION:
            raise ValueError("production staging context version mismatch")
        if not self.source_locator.is_absolute():
            raise ValueError("production staging source locator must be absolute")
        if self.source_ref.ref_type != "materialized_input_bundle":
            raise ValueError("production staging source ref type mismatch")
        local_files = _manifest_hashes(self.expected_local_manifest)
        staged_files = _manifest_hashes(self.expected_staged_manifest)
        if local_files != staged_files:
            raise ValueError("production staging manifests must bind the same files")
        semantic_hashes = (
            "structure_sha256",
            "script_sha256",
            "restart_sha256",
        )
        if any(
            getattr(self.expected_local_manifest, field)
            != getattr(self.expected_staged_manifest, field)
            for field in semantic_hashes
        ):
            raise ValueError("production staging semantic hashes must remain unchanged")
        if self.runner_profile_ref not in self.authorization.allowed_runner_profiles:
            raise ValueError("production staging runner profile is not authorized")
        if self.job_start_verifier_ref.ref_type != "job_start_manifest_verifier":
            raise ValueError("production staging job-start verifier ref type mismatch")
        return self


class ProductionSubmissionStagingResultV1(_FrozenModel):
    staged_locator: Path
    staged_ref: DomainRef
    manifest: SubmissionInputManifest
    production_isolation_attestation: ProductionIsolationAttestationV1
    remote_execution_binding: RemoteExecutionBindingV1


class _StagingAttemptPayloadV1(_FrozenModel):
    contract_version: str = PRODUCTION_SUBMISSION_STAGING_ATTEMPT_VERSION
    context_sha256: str = Field(pattern=_SHA256_PATTERN)
    retain_until: datetime
    retained_objects: tuple[RetainedSubmissionObjectBindingV1, ...] = ()
    remote_workdir_created: bool = False
    uploaded_hashes: tuple[SubmissionHashBinding, ...] = ()
    signer_key_id: str = Field(pattern=_KEY_ID_PATTERN)
    started_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def validate_payload(self) -> Self:
        if self.contract_version != PRODUCTION_SUBMISSION_STAGING_ATTEMPT_VERSION:
            raise ValueError("production staging attempt version mismatch")
        for value, label in (
            (self.retain_until, "production staging attempt retain_until"),
            (self.started_at, "production staging attempt started_at"),
            (self.updated_at, "production staging attempt updated_at"),
        ):
            _require_aware(value, label)
        if self.retain_until <= self.started_at:
            raise ValueError("production staging attempt retention window is invalid")
        if self.updated_at < self.started_at:
            raise ValueError("production staging attempt update time is invalid")
        retained_labels = [item.label for item in self.retained_objects]
        uploaded_labels = [item.label for item in self.uploaded_hashes]
        if len(retained_labels) != len(set(retained_labels)):
            raise ValueError("production staging attempt retained labels are duplicated")
        if len(uploaded_labels) != len(set(uploaded_labels)):
            raise ValueError("production staging attempt uploaded labels are duplicated")
        if uploaded_labels and not self.remote_workdir_created:
            raise ValueError("production staging attempt uploads require a remote workdir")
        return self


class ProductionSubmissionStagingAttemptV1(_FrozenModel):
    payload_sha256: str = Field(pattern=_SHA256_PATTERN)
    payload: _StagingAttemptPayloadV1
    signature_b64: str = Field(min_length=1)

    @classmethod
    def issue(
        cls,
        *,
        payload: _StagingAttemptPayloadV1,
        signing_identity: ProductionIsolationSigningIdentity,
    ) -> ProductionSubmissionStagingAttemptV1:
        checked = _StagingAttemptPayloadV1.model_validate(payload.model_dump(mode="python"))
        payload_bytes = _canonical_json_bytes(checked.model_dump(mode="json"))
        return cls(
            payload_sha256=sha256(payload_bytes).hexdigest(),
            payload=checked,
            signature_b64=signing_identity.sign(payload_bytes),
        )

    @field_validator("signature_b64")
    @classmethod
    def validate_signature_encoding(cls, value: str) -> str:
        _decode_ed25519_signature(value, "production staging attempt")
        return value

    @model_validator(mode="after")
    def validate_attempt(self) -> Self:
        expected = sha256(_canonical_json_bytes(self.payload.model_dump(mode="json"))).hexdigest()
        if self.payload_sha256 != expected:
            raise ValueError("production staging attempt payload hash mismatch")
        return self


class _StagingDescriptorPayloadV1(_FrozenModel):
    contract_version: str = PRODUCTION_SUBMISSION_STAGING_DESCRIPTOR_VERSION
    context_sha256: str = Field(pattern=_SHA256_PATTERN)
    attempt_sha256: str = Field(pattern=_SHA256_PATTERN)
    result: ProductionSubmissionStagingResultV1
    staged_readback: TrustedSubmissionReadback
    retained_objects: tuple[RetainedSubmissionObjectBindingV1, ...] = Field(min_length=1)
    remote_hashes: tuple[SubmissionHashBinding, ...] = Field(min_length=1)
    signer_key_id: str = Field(pattern=_KEY_ID_PATTERN)
    created_at: datetime

    @model_validator(mode="after")
    def validate_payload(self) -> Self:
        if self.contract_version != PRODUCTION_SUBMISSION_STAGING_DESCRIPTOR_VERSION:
            raise ValueError("production staging descriptor version mismatch")
        _require_aware(self.created_at, "production staging descriptor created_at")
        if self.result.manifest != self.staged_readback.manifest:
            raise ValueError("production staging descriptor manifest mismatch")
        expected = _manifest_hashes(self.result.manifest)
        if {item.label: item.content_sha256 for item in self.retained_objects} != expected:
            raise ValueError("production staging retained-object manifest mismatch")
        if {item.label: item.sha256 for item in self.remote_hashes} != expected:
            raise ValueError("production staging remote manifest mismatch")
        binding = self.result.remote_execution_binding
        if binding.staged_readback_receipt_id != self.staged_readback.receipt_id:
            raise ValueError("production staging readback binding mismatch")
        return self


class ProductionSubmissionStagingDescriptorV1(_FrozenModel):
    payload_sha256: str = Field(pattern=_SHA256_PATTERN)
    payload: _StagingDescriptorPayloadV1
    signature_b64: str = Field(min_length=1)

    @classmethod
    def issue(
        cls,
        *,
        payload: _StagingDescriptorPayloadV1,
        signing_identity: ProductionIsolationSigningIdentity,
    ) -> ProductionSubmissionStagingDescriptorV1:
        checked = _StagingDescriptorPayloadV1.model_validate(payload.model_dump(mode="python"))
        payload_bytes = _canonical_json_bytes(checked.model_dump(mode="json"))
        return cls(
            payload_sha256=sha256(payload_bytes).hexdigest(),
            payload=checked,
            signature_b64=signing_identity.sign(payload_bytes),
        )

    @field_validator("signature_b64")
    @classmethod
    def validate_signature_encoding(cls, value: str) -> str:
        _decode_ed25519_signature(value, "production staging descriptor")
        return value

    @model_validator(mode="after")
    def validate_descriptor(self) -> Self:
        expected = sha256(_canonical_json_bytes(self.payload.model_dump(mode="json"))).hexdigest()
        if self.payload_sha256 != expected:
            raise ValueError("production staging descriptor payload hash mismatch")
        return self


class S3RetainedSubmissionObjectStore:
    """Narrow retained-object view over the project S3 adapter."""

    def __init__(
        self,
        *,
        adapter: S3ArtifactStoreAdapter,
        namespace_policy: ObjectStoreNamespacePolicy,
        ticket: AuthorizationTicketModel,
        operator: str,
        purpose: str,
        producer_ref: str,
        producing_run_id: str,
    ) -> None:
        if adapter.ticket != ticket:
            raise ValueError("retained submission store ticket mismatch")
        if adapter.profile.authorization_ref != ticket.authorization_ticket_id:
            raise ValueError("retained submission store profile authorization mismatch")
        self._adapter = adapter
        self._namespace_policy = namespace_policy
        self._ticket = ticket
        self._operator = operator
        self._purpose = purpose
        self._producer_ref = producer_ref
        self._producing_run_id = producing_run_id

    def retain(
        self,
        *,
        label: str,
        content: bytes,
        expected_sha256: str,
        retain_until: datetime,
    ) -> RetainedSubmissionObjectBindingV1:
        _validate_relative_label(label)
        if sha256(content).hexdigest() != expected_sha256:
            raise ValueError("retained submission object hash mismatch")
        prefix = self._namespace_policy.allowed_prefixes[0].rstrip("/")
        object_key = f"{prefix}/{label}"
        profile = self._adapter.profile
        command = (
            f"object.write:{profile.profile_id}:"
            f"{self._namespace_policy.namespace_id}:{expected_sha256}"
        )
        receipt = self._adapter.write(
            ObjectStoreWriteRequest(
                profile=profile,
                namespace_policy=self._namespace_policy,
                object_key=object_key,
                content=content,
                media_type="application/octet-stream",
                role=ArtifactRole.INPUT,
                producer_ref=self._producer_ref,
                producing_run_id=self._producing_run_id,
                authorization_ticket=self._ticket,
                operator=self._operator,
                purpose=self._purpose,
                idempotency_key=(
                    f"{self._namespace_policy.namespace_id}:{object_key}:{expected_sha256}"
                ),
                authorization_command=command,
                retain_until=retain_until,
            )
        )
        if receipt.status is not ObjectStoreWriteStatus.STORED or receipt.blockers:
            raise ValueError("retained submission object write was not admitted")
        required = (
            receipt.object_uri,
            receipt.manifest_uri,
            receipt.manifest_sha256,
            receipt.object_version_id,
            receipt.manifest_version_id,
            receipt.retain_until,
        )
        if any(value is None for value in required):
            raise ValueError("retained submission object write receipt is incomplete")
        if (
            receipt.content_sha256 != expected_sha256
            or receipt.retention_mode is not ObjectStoreRetentionMode.GOVERNANCE
            or not receipt.retention_verified
            or receipt.retain_until != retain_until
        ):
            raise ValueError("retained submission object retention readback mismatch")
        return RetainedSubmissionObjectBindingV1(
            label=label,
            object_key=object_key,
            content_sha256=expected_sha256,
            object_uri=str(receipt.object_uri),
            manifest_uri=str(receipt.manifest_uri),
            manifest_sha256=str(receipt.manifest_sha256),
            object_version_id=str(receipt.object_version_id),
            manifest_version_id=str(receipt.manifest_version_id),
            retain_until=retain_until,
        )

    def read_exact(self, binding: RetainedSubmissionObjectBindingV1) -> bytes:
        checked = RetainedSubmissionObjectBindingV1.model_validate(
            binding.model_dump(mode="python")
        )
        receipt = self._adapter.read(
            ObjectStoreReadRequest(
                profile=self._adapter.profile,
                namespace_policy=self._namespace_policy,
                object_key=checked.object_key,
                expected_sha256=checked.content_sha256,
                expected_manifest_sha256=checked.manifest_sha256,
                object_version_id=checked.object_version_id,
                manifest_version_id=checked.manifest_version_id,
            )
        )
        if (
            not receipt.integrity_verified
            or not receipt.retention_verified
            or receipt.retention_mode is not ObjectStoreRetentionMode.GOVERNANCE
            or receipt.retain_until != checked.retain_until
            or receipt.content_sha256 != checked.content_sha256
            or sha256(receipt.content).hexdigest() != checked.content_sha256
        ):
            raise ValueError("retained submission object exact readback mismatch")
        return receipt.content


class OpenSshScpUploader:
    def __init__(
        self,
        *,
        transport_profile: SshSlurmTransportProfile,
        scp_executable: str,
    ) -> None:
        name = re.split(r"[\\/]", scp_executable)[-1].lower()
        if name not in {"scp", "scp.exe"}:
            raise ValueError("production staging requires the OpenSSH scp executable")
        self.transport_profile = SshSlurmTransportProfile.model_validate(
            transport_profile.model_dump(mode="python")
        )
        self.scp_executable = scp_executable

    def upload_bytes(
        self,
        *,
        target: str,
        remote_workdir: str,
        relative_path: str,
        content: bytes,
        timeout_seconds: int,
    ) -> RemoteCommandResult:
        profile = self.transport_profile
        if target != profile.ssh_target:
            raise ValueError("SCP target does not match the transport profile")
        _validate_remote_workdir(profile, remote_workdir)
        _validate_relative_label(relative_path)
        if timeout_seconds < 1 or timeout_seconds > profile.command_timeout_seconds:
            raise ValueError("SCP timeout exceeds the transport profile")
        descriptor, temporary_name = tempfile.mkstemp(prefix="chem-compute-stage-")
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            destination = f"{target}:{remote_workdir}/{relative_path}"
            command = [
                self.scp_executable,
                "-q",
                "-o",
                "BatchMode=yes",
                "-o",
                "ClearAllForwardings=yes",
                "-o",
                "PermitLocalCommand=no",
                "-o",
                "StrictHostKeyChecking=yes",
                "-o",
                f"ConnectTimeout={profile.connect_timeout_seconds}",
                str(temporary),
                destination,
            ]
            try:
                result = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_seconds,
                    check=False,
                    shell=False,
                )
            except subprocess.TimeoutExpired as exc:
                return RemoteCommandResult(
                    return_code=124,
                    stdout=_subprocess_text(exc.stdout),
                    stderr=_subprocess_text(exc.stderr),
                    timed_out=True,
                )
            except OSError as exc:
                return RemoteCommandResult(return_code=127, stderr=f"SCP unavailable: {exc}")
            return RemoteCommandResult(
                return_code=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        finally:
            temporary.unlink(missing_ok=True)


class ProductionSubmissionStagingSession:
    def __init__(
        self,
        *,
        project_root: Path,
        descriptor_root: Path,
        context: ProductionSubmissionStagingContextV1,
        retained_store: RetainedSubmissionObjectStorePort,
        transport_profile: SshSlurmTransportProfile,
        executor: RemoteCommandExecutor,
        uploader: RemoteFileUploader,
        signing_identity: ProductionIsolationSigningIdentity,
        retention_days: int,
        attestation_validity_seconds: int,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.project_root = project_root.resolve(strict=False)
        self.descriptor_root = descriptor_root.resolve(strict=False)
        self.context = ProductionSubmissionStagingContextV1.model_validate(
            context.model_dump(mode="python")
        )
        self.expected_staged_manifest = self.context.expected_staged_manifest
        self._retained_store = retained_store
        self.transport_profile = SshSlurmTransportProfile.model_validate(
            transport_profile.model_dump(mode="python")
        )
        self._executor = executor
        self._uploader = uploader
        self._signing_identity = signing_identity
        self._retention_days = retention_days
        self._attestation_validity_seconds = attestation_validity_seconds
        self._clock = clock or (lambda: datetime.now(UTC))
        self._validate_configuration()

    def read_local(
        self,
        *,
        source_locator: Path,
        source_ref: DomainRef,
    ) -> TrustedSubmissionReadback:
        self._validate_bound_source(source_locator, source_ref)
        self._read_source_bytes()
        context = self.context
        requirement = context.production_isolation_requirement
        return TrustedSubmissionReadback.issue(
            manifest=context.expected_local_manifest,
            authorization_ref=context.authorization.authorization_id,
            runner_profile_ref=context.runner_profile_ref,
            service_identity=requirement.service_identity,
            caller_identity=requirement.caller_identity,
            scheduler_identity=requirement.scheduler_identity,
            isolation_authority_ref=requirement.authority_ref,
            read_at=_utc(self._clock()),
            content_addressed=False,
            immutable=False,
            path_safety_verified=True,
            overwrite_allowed=True,
            production_isolation_verified=False,
        )

    def stage(
        self,
        *,
        source_locator: Path,
        source_ref: DomainRef,
    ) -> ProductionSubmissionStagingResultV1:
        self._validate_bound_source(source_locator, source_ref)
        descriptor_path = self._descriptor_path()
        if descriptor_path.exists():
            return self._load_descriptor(descriptor_path).payload.result
        source_bytes = self._read_source_bytes()
        now = _utc(self._clock())
        self._validate_authorization(source_bytes, now=now)
        attempt = self._load_or_create_attempt(now=now)
        retained = list(attempt.payload.retained_objects)
        retained_by_label = {item.label: item for item in retained}
        for item in self.context.expected_staged_manifest.files:
            binding = retained_by_label.get(item.label)
            if binding is None:
                binding = self._retained_store.retain(
                    label=item.label,
                    content=source_bytes[item.label],
                    expected_sha256=item.sha256,
                    retain_until=attempt.payload.retain_until,
                )
            if (
                binding.content_sha256 != item.sha256
                or binding.retain_until != attempt.payload.retain_until
            ):
                raise ValueError("retained submission attempt binding mismatch")
            persisted = self._retained_store.read_exact(binding)
            if sha256(persisted).hexdigest() != item.sha256:
                raise ValueError("retained submission object readback hash mismatch")
            if item.label not in retained_by_label:
                retained.append(binding)
                retained_by_label[item.label] = binding
                attempt = self._advance_attempt(
                    attempt,
                    retained_objects=tuple(retained),
                )

        if not attempt.payload.remote_workdir_created:
            self._create_remote_workdir()
            attempt = self._advance_attempt(
                attempt,
                remote_workdir_created=True,
            )

        uploaded = list(attempt.payload.uploaded_hashes)
        uploaded_by_label = {item.label: item for item in uploaded}
        if uploaded:
            recovered_hashes = self._read_remote_hashes(
                [item.label for item in uploaded],
                operation="remote staging recovery hash readback",
            )
            if recovered_hashes != {item.label: item.sha256 for item in uploaded}:
                raise ValueError("remote staging recovery manifest hash mismatch")

        for item in self.context.expected_staged_manifest.files:
            if item.label in uploaded_by_label:
                continue
            self._require_authorized_command(
                ["scp", item.sha256, self.context.remote_workdir, item.label]
            )
            result = self._uploader.upload_bytes(
                target=self.transport_profile.ssh_target,
                remote_workdir=self.context.remote_workdir,
                relative_path=item.label,
                content=source_bytes[item.label],
                timeout_seconds=self.transport_profile.command_timeout_seconds,
            )
            _require_remote_success(result, f"SCP upload {item.label}")
            observed = self._read_remote_hashes(
                [item.label],
                operation=f"remote staging hash readback {item.label}",
            )
            if observed != {item.label: item.sha256}:
                raise ValueError(f"remote staging file hash mismatch: {item.label}")
            uploaded_binding = SubmissionHashBinding(
                label=item.label,
                sha256=item.sha256,
            )
            uploaded.append(uploaded_binding)
            uploaded_by_label[item.label] = uploaded_binding
            attempt = self._advance_attempt(
                attempt,
                uploaded_hashes=tuple(uploaded),
            )

        labels = [item.label for item in self.context.expected_staged_manifest.files]
        remote_hashes = self._read_remote_hashes(
            labels,
            operation="remote staging hash readback",
        )
        expected_hashes = _manifest_hashes(self.context.expected_staged_manifest)
        if remote_hashes != expected_hashes:
            raise ValueError("remote staging manifest hash mismatch")
        remote_bindings = tuple(
            SubmissionHashBinding(label=label, sha256=remote_hashes[label]) for label in labels
        )

        staged_ref = DomainRef(
            ref_id=(
                f"immutable-vasp-staging.{self.context.expected_staged_manifest.content_sha256}"
            ),
            ref_type="immutable_vasp_staging",
        )
        requirement = self.context.production_isolation_requirement
        staged_readback = TrustedSubmissionReadback.issue(
            manifest=self.context.expected_staged_manifest,
            authorization_ref=self.context.authorization.authorization_id,
            runner_profile_ref=self.context.runner_profile_ref,
            service_identity=requirement.service_identity,
            caller_identity=requirement.caller_identity,
            scheduler_identity=requirement.scheduler_identity,
            isolation_authority_ref=requirement.authority_ref,
            read_at=now,
            content_addressed=True,
            immutable=True,
            path_safety_verified=True,
            overwrite_allowed=False,
            production_isolation_verified=True,
        )
        isolation_binding = ProductionIsolationBindingV1(
            campaign_id=self.context.campaign_id,
            task_key=self.context.task_key,
            manifest_sha256=self.context.expected_staged_manifest.content_sha256,
            namespace=self.context.expected_staged_manifest.namespace,
            staged_ref=staged_ref,
            staged_readback_receipt_id=staged_readback.receipt_id,
            authorization_ref=self.context.authorization.authorization_id,
            runner_profile_ref=self.context.runner_profile_ref,
            requirement=requirement,
        )
        expires_at = min(
            now + timedelta(seconds=self._attestation_validity_seconds),
            _utc(self.context.authorization.expires_at),
        )
        if expires_at <= now:
            raise ValueError("production staging attestation validity window is empty")
        claims = ProductionIsolationAttestationClaimsV1(
            binding=isolation_binding,
            authority_key_id=self._signing_identity.key_id,
            issued_at=now,
            expires_at=expires_at,
        )
        attestation = ProductionIsolationAttestationV1.issue(
            claims=claims,
            signature_b64=self._signing_identity.sign(
                production_isolation_attestation_payload_bytes(claims)
            ),
        )
        remote_binding = RemoteExecutionBindingV1.issue(
            runner_profile_ref=self.context.runner_profile_ref,
            transport_target=self.transport_profile.ssh_target,
            namespace=self.context.expected_staged_manifest.namespace,
            remote_workdir=self.context.remote_workdir,
            staged_ref=staged_ref,
            staged_manifest_sha256=self.context.expected_staged_manifest.content_sha256,
            staged_readback_receipt_id=staged_readback.receipt_id,
            authorization_ref=self.context.authorization.authorization_id,
            service_identity=requirement.service_identity,
            scheduler_identity=requirement.scheduler_identity,
            job_start_verifier_ref=self.context.job_start_verifier_ref,
        )
        staging_result = ProductionSubmissionStagingResultV1(
            staged_locator=descriptor_path,
            staged_ref=staged_ref,
            manifest=self.context.expected_staged_manifest,
            production_isolation_attestation=attestation,
            remote_execution_binding=remote_binding,
        )
        payload = _StagingDescriptorPayloadV1(
            context_sha256=_model_sha256(self.context),
            attempt_sha256=attempt.payload_sha256,
            result=staging_result,
            staged_readback=staged_readback,
            retained_objects=tuple(retained),
            remote_hashes=remote_bindings,
            signer_key_id=self._signing_identity.key_id,
            created_at=now,
        )
        descriptor = ProductionSubmissionStagingDescriptorV1.issue(
            payload=payload,
            signing_identity=self._signing_identity,
        )
        self._write_descriptor(descriptor_path, descriptor)
        return staging_result

    def readback(self, *, staged_locator: Path) -> TrustedSubmissionReadback:
        descriptor = self._load_descriptor(staged_locator)
        for binding in descriptor.payload.retained_objects:
            content = self._retained_store.read_exact(binding)
            if sha256(content).hexdigest() != binding.content_sha256:
                raise ValueError("production staging retained readback drift")
        return descriptor.payload.staged_readback

    def resolve_manifest(
        self,
        binding: RemoteExecutionBindingV1,
    ) -> SubmissionInputManifest:
        descriptor = self._load_descriptor(self._descriptor_path())
        if descriptor.payload.result.remote_execution_binding != binding:
            raise ValueError("production staging manifest binding mismatch")
        return descriptor.payload.result.manifest

    def _validate_configuration(self) -> None:
        if self._retention_days < 1:
            raise ValueError("production staging retention must be at least one day")
        if not 1 <= self._attestation_validity_seconds <= 3600:
            raise ValueError("production staging attestation validity is out of bounds")
        if not self.project_root.is_absolute() or not self.descriptor_root.is_absolute():
            raise ValueError("production staging roots must be absolute")
        _require_within(self.descriptor_root, self.project_root, "descriptor root")
        _require_within(
            self.context.source_locator.resolve(strict=False),
            self.project_root,
            "source locator",
        )
        if self.transport_profile.profile_id != self.context.runner_profile_ref:
            raise ValueError("production staging transport profile mismatch")
        for dependency in (self._executor, self._uploader):
            profile = SshSlurmTransportProfile.model_validate(
                dependency.transport_profile.model_dump(mode="python")
            )
            if profile != self.transport_profile:
                raise ValueError("production staging transport dependency mismatch")
        if not re.fullmatch(_KEY_ID_PATTERN, self._signing_identity.key_id):
            raise ValueError("production staging signing key id is invalid")
        _validate_remote_workdir(
            self.transport_profile,
            self.context.remote_workdir,
            namespace=self.context.expected_staged_manifest.namespace,
        )

    def _validate_bound_source(self, source_locator: Path, source_ref: DomainRef) -> None:
        if source_locator.resolve(strict=False) != self.context.source_locator.resolve(
            strict=False
        ):
            raise ValueError("production staging source locator mismatch")
        if source_ref != self.context.source_ref:
            raise ValueError("production staging source ref mismatch")

    def _read_source_bytes(self) -> dict[str, bytes]:
        source = self.context.source_locator
        if not source.exists() or not source.is_dir() or source.is_symlink():
            raise ValueError("production staging source directory is unavailable")
        resolved_source = source.resolve(strict=True)
        _require_within(resolved_source, self.project_root, "source locator")
        actual_files: set[str] = set()
        for candidate in source.rglob("*"):
            if candidate.is_symlink():
                raise ValueError("production staging source contains a symlink")
            if candidate.is_file():
                actual_files.add(candidate.relative_to(source).as_posix())
        expected = _manifest_hashes(self.context.expected_local_manifest)
        if actual_files != set(expected):
            raise ValueError("production staging source file set mismatch")
        contents: dict[str, bytes] = {}
        for label, expected_sha256 in expected.items():
            _validate_relative_label(label)
            path = source.joinpath(*PurePosixPath(label).parts)
            resolved = path.resolve(strict=True)
            _require_within(resolved, resolved_source, "source file")
            if not resolved.is_file() or path.is_symlink():
                raise ValueError("production staging source file is invalid")
            before = path.stat()
            content = path.read_bytes()
            after = path.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError("production staging source changed during read")
            if sha256(content).hexdigest() != expected_sha256:
                raise ValueError("source manifest hash mismatch")
            contents[label] = content
        return contents

    def _validate_authorization(self, source_bytes: dict[str, bytes], *, now: datetime) -> None:
        authorization = self.context.authorization
        blockers: list[str] = []
        if authorization.authorization_ticket_ref is None:
            blockers.append("missing_authorization_ticket")
        if "run.stage" not in authorization.allowed_actions:
            blockers.append("run_stage_not_authorized")
        if authorization.target_environment != (f"cluster:{self.transport_profile.ssh_target}"):
            blockers.append("staging_target_not_authorized")
        if self.context.runner_profile_ref not in authorization.allowed_runner_profiles:
            blockers.append("staging_runner_profile_not_authorized")
        if self.transport_profile.plugin_id not in authorization.allowed_plugins:
            blockers.append("staging_plugin_not_authorized")
        if _utc(authorization.expires_at) <= now:
            blockers.append("compute_authorization_expired")
        if not authorization.stop_conditions:
            blockers.append("missing_stop_conditions")
        total_bytes = sum(len(content) for content in source_bytes.values())
        if total_bytes > authorization.max_storage_gb * 1024**3:
            blockers.append("staging_storage_budget_exceeded")
        if blockers:
            raise ValueError("production staging authorization failed: " + ",".join(blockers))
        for _, command in self._remote_workdir_commands():
            self._require_authorized_command(command)
        parent_dirs = sorted(
            {PurePosixPath(label).parts[0] for label in source_bytes if "/" in label}
        )
        if parent_dirs:
            self._require_authorized_command(["mkdir", "--", *parent_dirs])
        for item in self.context.expected_staged_manifest.files:
            self._require_authorized_command(
                ["scp", item.sha256, self.context.remote_workdir, item.label]
            )
        self._require_authorized_command(
            ["sha256sum", *(item.label for item in self.context.expected_staged_manifest.files)]
        )

    def _require_authorized_command(self, command: list[str]) -> None:
        text = " ".join(command)
        if not text or not any(
            fnmatch.fnmatchcase(text, pattern)
            for pattern in self.context.authorization.allowed_commands
        ):
            raise ValueError(f"production staging command is not authorized: {text}")

    def _remote_workdir_commands(self) -> list[tuple[str, list[str]]]:
        root = PurePosixPath(self.transport_profile.remote_root)
        workdir = PurePosixPath(self.context.remote_workdir)
        relative = workdir.relative_to(root)
        if len(relative.parts) < 2:
            raise ValueError("remote staging workdir requires an existing child anchor")
        anchor = root / relative.parts[0]
        parent_parts = relative.parts[1:-1]
        commands: list[tuple[str, list[str]]] = []
        if parent_parts:
            parent = PurePosixPath(*parent_parts)
            commands.append((str(anchor), ["mkdir", "-p", "--", str(parent)]))
        leaf_parent = anchor.joinpath(*parent_parts)
        commands.append((str(leaf_parent), ["mkdir", "--", relative.parts[-1]]))
        return commands

    def _create_remote_workdir(self) -> None:
        for command_workdir, command in self._remote_workdir_commands():
            result = self._executor.run(
                target=self.transport_profile.ssh_target,
                workdir=command_workdir,
                command=command,
                timeout_seconds=self.transport_profile.command_timeout_seconds,
            )
            _require_remote_success(result, "remote staging workdir creation")
        parent_dirs = sorted(
            {
                PurePosixPath(item.label).parts[0]
                for item in self.context.expected_staged_manifest.files
                if "/" in item.label
            }
        )
        if parent_dirs:
            command = ["mkdir", "--", *parent_dirs]
            result = self._executor.run(
                target=self.transport_profile.ssh_target,
                workdir=self.context.remote_workdir,
                command=command,
                timeout_seconds=self.transport_profile.command_timeout_seconds,
            )
            _require_remote_success(result, "remote staging subdirectory creation")

    def _read_remote_hashes(
        self,
        labels: list[str],
        *,
        operation: str,
    ) -> dict[str, str]:
        command = ["sha256sum", *labels]
        self._require_authorized_command(command)
        result = self._executor.run(
            target=self.transport_profile.ssh_target,
            workdir=self.context.remote_workdir,
            command=command,
            timeout_seconds=self.transport_profile.command_timeout_seconds,
        )
        _require_remote_success(result, operation)
        return _parse_remote_hashes(result.stdout)

    def _load_or_create_attempt(
        self,
        *,
        now: datetime,
    ) -> ProductionSubmissionStagingAttemptV1:
        path = self._attempt_path()
        if path.exists():
            return self._load_attempt(path)
        payload = _StagingAttemptPayloadV1(
            context_sha256=_model_sha256(self.context),
            retain_until=now + timedelta(days=self._retention_days),
            signer_key_id=self._signing_identity.key_id,
            started_at=now,
            updated_at=now,
        )
        attempt = ProductionSubmissionStagingAttemptV1.issue(
            payload=payload,
            signing_identity=self._signing_identity,
        )
        self._write_new_attempt(path, attempt)
        return attempt

    def _advance_attempt(
        self,
        attempt: ProductionSubmissionStagingAttemptV1,
        **updates: object,
    ) -> ProductionSubmissionStagingAttemptV1:
        current = self._load_attempt(self._attempt_path())
        if current.payload_sha256 != attempt.payload_sha256:
            raise ValueError("production staging attempt changed concurrently")
        values = attempt.payload.model_dump(mode="python")
        values.update(updates)
        values["updated_at"] = _utc(self._clock())
        payload = _StagingAttemptPayloadV1.model_validate(values)
        advanced = ProductionSubmissionStagingAttemptV1.issue(
            payload=payload,
            signing_identity=self._signing_identity,
        )
        self._replace_attempt(self._attempt_path(), advanced)
        return advanced

    def _validate_attempt_progress(
        self,
        attempt: ProductionSubmissionStagingAttemptV1,
    ) -> None:
        payload = attempt.payload
        expected = list(self.context.expected_staged_manifest.files)
        expected_labels = [item.label for item in expected]
        retained_labels = [item.label for item in payload.retained_objects]
        uploaded_labels = [item.label for item in payload.uploaded_hashes]
        if retained_labels != expected_labels[: len(retained_labels)]:
            raise ValueError("production staging retained progress is not an ordered prefix")
        if uploaded_labels != expected_labels[: len(uploaded_labels)]:
            raise ValueError("production staging upload progress is not an ordered prefix")
        expected_hashes = {item.label: item.sha256 for item in expected}
        if any(
            item.content_sha256 != expected_hashes[item.label]
            or item.retain_until != payload.retain_until
            for item in payload.retained_objects
        ):
            raise ValueError("production staging retained progress binding mismatch")
        if any(item.sha256 != expected_hashes[item.label] for item in payload.uploaded_hashes):
            raise ValueError("production staging upload progress binding mismatch")
        if payload.remote_workdir_created and retained_labels != expected_labels:
            raise ValueError("production staging remote workdir predates retained inputs")
        if uploaded_labels and retained_labels != expected_labels:
            raise ValueError("production staging uploads predate retained inputs")

    def _attempt_path(self) -> Path:
        digest = _model_sha256(self.context)
        return (self.descriptor_root / f"{digest}.attempt.json").resolve(strict=False)

    def _descriptor_path(self) -> Path:
        digest = _model_sha256(self.context)
        return (self.descriptor_root / f"{digest}.json").resolve(strict=False)

    def _write_new_attempt(
        self,
        path: Path,
        attempt: ProductionSubmissionStagingAttemptV1,
    ) -> None:
        _require_within(path, self.descriptor_root, "staging attempt")
        self.descriptor_root.mkdir(parents=True, exist_ok=True)
        data = _canonical_json_bytes(attempt.model_dump(mode="json")) + b"\n"
        file_descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(file_descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            path.unlink(missing_ok=True)
            raise

    def _replace_attempt(
        self,
        path: Path,
        attempt: ProductionSubmissionStagingAttemptV1,
    ) -> None:
        checked_path = path.resolve(strict=True)
        _require_within(checked_path, self.descriptor_root, "staging attempt")
        if checked_path != self._attempt_path() or checked_path.is_symlink():
            raise ValueError("production staging attempt locator mismatch")
        data = _canonical_json_bytes(attempt.model_dump(mode="json")) + b"\n"
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{path.stem}.",
            suffix=".tmp",
            dir=self.descriptor_root,
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, checked_path)
        finally:
            temporary.unlink(missing_ok=True)

    def _load_attempt(self, path: Path) -> ProductionSubmissionStagingAttemptV1:
        checked_path = path.resolve(strict=True)
        _require_within(checked_path, self.descriptor_root, "staging attempt")
        if checked_path != self._attempt_path() or checked_path.is_symlink():
            raise ValueError("production staging attempt locator mismatch")
        attempt = ProductionSubmissionStagingAttemptV1.model_validate_json(
            checked_path.read_bytes()
        )
        payload_bytes = _canonical_json_bytes(attempt.payload.model_dump(mode="json"))
        if (
            attempt.payload.context_sha256 != _model_sha256(self.context)
            or attempt.payload.signer_key_id != self._signing_identity.key_id
            or not self._signing_identity.verify(payload_bytes, attempt.signature_b64)
        ):
            raise ValueError("production staging attempt signature or context mismatch")
        self._validate_attempt_progress(attempt)
        return attempt

    def _write_descriptor(
        self,
        path: Path,
        descriptor: ProductionSubmissionStagingDescriptorV1,
    ) -> None:
        _require_within(path, self.descriptor_root, "staging descriptor")
        self.descriptor_root.mkdir(parents=True, exist_ok=True)
        data = _canonical_json_bytes(descriptor.model_dump(mode="json")) + b"\n"
        file_descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(file_descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            path.unlink(missing_ok=True)
            raise

    def _load_descriptor(self, path: Path) -> ProductionSubmissionStagingDescriptorV1:
        checked_path = path.resolve(strict=True)
        _require_within(checked_path, self.descriptor_root, "staging descriptor")
        if checked_path != self._descriptor_path() or checked_path.is_symlink():
            raise ValueError("production staging descriptor locator mismatch")
        descriptor = ProductionSubmissionStagingDescriptorV1.model_validate_json(
            checked_path.read_bytes()
        )
        attempt = self._load_attempt(self._attempt_path())
        payload_bytes = _canonical_json_bytes(descriptor.payload.model_dump(mode="json"))
        if (
            descriptor.payload.context_sha256 != _model_sha256(self.context)
            or descriptor.payload.attempt_sha256 != attempt.payload_sha256
            or descriptor.payload.retained_objects != attempt.payload.retained_objects
            or descriptor.payload.remote_hashes != attempt.payload.uploaded_hashes
            or descriptor.payload.signer_key_id != self._signing_identity.key_id
            or not self._signing_identity.verify(payload_bytes, descriptor.signature_b64)
        ):
            raise ValueError("production staging descriptor signature or context mismatch")
        return descriptor


def _validate_remote_workdir(
    profile: SshSlurmTransportProfile,
    remote_workdir: str,
    *,
    namespace: str | None = None,
) -> PurePosixPath:
    if _SAFE_REMOTE_PATH.fullmatch(profile.remote_root) is None:
        raise ValueError("production staging remote root contains unsafe characters")
    if _SAFE_REMOTE_PATH.fullmatch(remote_workdir) is None:
        raise ValueError("production staging remote workdir contains unsafe characters")
    root = PurePosixPath(profile.remote_root)
    workdir = PurePosixPath(remote_workdir)
    try:
        relative = workdir.relative_to(root)
    except ValueError as exc:
        raise ValueError("production staging remote workdir is outside the remote root") from exc
    if not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
        raise ValueError("production staging remote workdir must be a bounded request child")
    if namespace is not None and relative.as_posix() != namespace:
        raise ValueError("production staging remote workdir namespace mismatch")
    return workdir


def _validate_relative_label(label: str) -> PurePosixPath:
    path = PurePosixPath(label)
    if (
        not label
        or path.is_absolute()
        or "\\" in label
        or any(part in {"", ".", ".."} for part in path.parts)
        or any(character in label for character in "\r\n\0")
        or len(path.parts) > 2
        or any(re.fullmatch(r"[A-Za-z0-9._+-]+", part) is None for part in path.parts)
    ):
        raise ValueError("production staging label is not a safe relative path")
    return path


def _parse_remote_hashes(stdout: str) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for line in stdout.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+)", line.strip())
        if match is None:
            raise ValueError("remote staging hash output is malformed")
        label = match.group(2)
        _validate_relative_label(label)
        if label in hashes:
            raise ValueError("remote staging hash output contains duplicates")
        hashes[label] = match.group(1).lower()
    if not hashes:
        raise ValueError("remote staging hash output is empty")
    return hashes


def _decode_ed25519_signature(value: str, label: str) -> bytes:
    try:
        signature = base64.b64decode(value.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise ValueError(f"{label} signature is invalid") from exc
    if len(signature) != 64:
        raise ValueError(f"{label} signature must contain 64 bytes")
    return signature


def _manifest_hashes(manifest: SubmissionInputManifest) -> dict[str, str]:
    return {item.label: item.sha256 for item in manifest.files}


def _require_remote_success(result: RemoteCommandResult, label: str) -> None:
    if result.timed_out:
        raise ValueError(f"{label} timed out")
    if result.return_code != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "no remote output"
        raise ValueError(f"{label} failed with exit code {result.return_code}: {detail}")


def _require_within(path: Path, root: Path, label: str) -> None:
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"production staging {label} escapes the project boundary") from exc


def _model_sha256(model: BaseModel) -> str:
    return sha256(_canonical_json_bytes(model.model_dump(mode="json"))).hexdigest()


def _canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")


def _utc(value: datetime) -> datetime:
    _require_aware(value, "timestamp")
    return value.astimezone(UTC)


def _require_aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")


def _subprocess_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


__all__ = [
    "PRODUCTION_SUBMISSION_STAGING_ATTEMPT_VERSION",
    "PRODUCTION_SUBMISSION_STAGING_CONTEXT_VERSION",
    "PRODUCTION_SUBMISSION_STAGING_DESCRIPTOR_VERSION",
    "OpenSshScpUploader",
    "ProductionIsolationSigningIdentity",
    "ProductionSubmissionStagingAttemptV1",
    "ProductionSubmissionStagingContextV1",
    "ProductionSubmissionStagingDescriptorV1",
    "ProductionSubmissionStagingResultV1",
    "ProductionSubmissionStagingSession",
    "RemoteFileUploader",
    "RetainedSubmissionObjectBindingV1",
    "RetainedSubmissionObjectStorePort",
    "S3RetainedSubmissionObjectStore",
]
