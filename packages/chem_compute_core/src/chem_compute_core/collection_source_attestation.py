"""Contracts for observed and signed remote artifact collections.

The observation contract records unsigned collection facts only. The separate
source-attestation contract describes evidence from a trusted runner issuer. A
collection manifest, project lease, or caller-supplied ticket is not an
attestation by itself; these contracts do not authorize transport.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Literal, Protocol, Self, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from chem_compute_core.contracts import DomainRef

REMOTE_COLLECTION_SOURCE_ATTESTATION_CONTRACT_VERSION = (
    "chem_compute_core.remote_collection_source_attestation.v1"
)
REMOTE_COLLECTION_SOURCE_VERIFICATION_CONTRACT_VERSION = (
    "chem_compute_core.remote_collection_source_verification.v1"
)
REMOTE_COLLECTION_OBSERVATION_CONTRACT_VERSION = (
    "chem_compute_core.remote_collection_observation.v1"
)
_SHA256_PATTERN = "^[0-9a-f]{64}$"
_ED25519_KEY_ID_PATTERN = "^ed25519\\.[0-9a-f]{64}$"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RemoteCollectionArtifactV1(_FrozenModel):
    """One immutable artifact observation from a completed collection."""

    artifact_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    role: str = Field(min_length=1)
    byte_size: int = Field(ge=0)
    sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("sha256")
    @classmethod
    def normalize_sha256(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_artifact(self) -> Self:
        if self.name != PurePosixPath(self.name).name or self.name in {".", ".."}:
            raise ValueError("remote collection artifact name must be a safe basename")
        if "/" in self.name or "\\" in self.name:
            raise ValueError("remote collection artifact name must not contain a path")
        return self


class RemoteCollectionObservationArtifactRequestV1(_FrozenModel):
    """One declared name and role in an unsigned remote collection observation."""

    name: str = Field(min_length=1)
    role: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_artifact_request(self) -> Self:
        _validate_collection_artifact_name(self.name)
        return self


class RemoteCollectionObservedArtifactV1(_FrozenModel):
    """One file's measured size and local/remote content digests."""

    name: str = Field(min_length=1)
    role: str = Field(min_length=1)
    byte_size: StrictInt = Field(ge=0)
    local_sha256: str = Field(pattern=_SHA256_PATTERN)
    remote_sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("local_sha256", "remote_sha256")
    @classmethod
    def normalize_sha256(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_observed_artifact(self) -> Self:
        _validate_collection_artifact_name(self.name)
        if self.local_sha256 != self.remote_sha256:
            raise ValueError("collection observation local and remote SHA-256 must match")
        return self


class RemoteCollectionObservationV1(_FrozenModel):
    """Unsigned, readback-backed facts about one declared remote collection."""

    contract_version: str = REMOTE_COLLECTION_OBSERVATION_CONTRACT_VERSION
    engine: str = Field(min_length=1)
    backend: Literal["remote"] = "remote"
    target: str = Field(min_length=1)
    resolved_remote_workdir: str = Field(min_length=1)
    requested_artifacts: tuple[RemoteCollectionObservationArtifactRequestV1, ...] = Field(
        min_length=1
    )
    artifacts: tuple[RemoteCollectionObservedArtifactV1, ...] = Field(min_length=1)
    manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    collection_result_sha256: str = Field(pattern=_SHA256_PATTERN)
    source_issuance_authenticated: Literal[False] = False

    @classmethod
    def issue(
        cls,
        *,
        engine: str,
        target: str,
        resolved_remote_workdir: str,
        requested_artifacts: Sequence[object],
        artifacts: Sequence[object],
    ) -> Self:
        requested = tuple(
            sorted(
                (
                    _validated_observation_model(RemoteCollectionObservationArtifactRequestV1, item)
                    for item in requested_artifacts
                ),
                key=lambda item: item.name,
            )
        )
        observed = tuple(
            sorted(
                (
                    _validated_observation_model(RemoteCollectionObservedArtifactV1, item)
                    for item in artifacts
                ),
                key=lambda item: item.name,
            )
        )
        manifest_sha256 = _collection_observation_manifest_sha256(
            engine=engine,
            backend="remote",
            target=target,
            resolved_remote_workdir=resolved_remote_workdir,
            requested_artifacts=requested,
        )
        collection_result_sha256 = _collection_observation_result_sha256(
            manifest_sha256=manifest_sha256,
            artifacts=observed,
        )
        return cls(
            engine=engine,
            target=target,
            resolved_remote_workdir=resolved_remote_workdir,
            requested_artifacts=requested,
            artifacts=observed,
            manifest_sha256=manifest_sha256,
            collection_result_sha256=collection_result_sha256,
        )

    @model_validator(mode="after")
    def validate_observation(self) -> Self:
        if self.contract_version != REMOTE_COLLECTION_OBSERVATION_CONTRACT_VERSION:
            raise ValueError("remote collection observation contract version mismatch")
        if not self.target.strip() or self.target != self.target.strip():
            raise ValueError("remote collection observation target must be normalized")
        workdir = self.resolved_remote_workdir
        parts = PurePosixPath(workdir).parts
        if (
            not workdir.startswith("/")
            or "\\" in workdir
            or "//" in workdir
            or str(PurePosixPath(workdir)) != workdir
            or any(part in {".", ".."} for part in parts)
        ):
            raise ValueError(
                "remote collection observation workdir must be normalized absolute POSIX"
            )
        requested_names = tuple(item.name for item in self.requested_artifacts)
        observed_names = tuple(item.name for item in self.artifacts)
        if len(set(requested_names)) != len(requested_names):
            raise ValueError("remote collection observation requested names must be unique")
        if len(set(observed_names)) != len(observed_names):
            raise ValueError("remote collection observation observed names must be unique")
        if requested_names != tuple(sorted(requested_names)):
            raise ValueError("remote collection observation requested artifacts must be sorted")
        if observed_names != tuple(sorted(observed_names)):
            raise ValueError("remote collection observation artifacts must be sorted")
        requested_roles = {item.name: item.role for item in self.requested_artifacts}
        observed_roles = {item.name: item.role for item in self.artifacts}
        if requested_names != observed_names or requested_roles != observed_roles:
            raise ValueError(
                "observed artifact names and roles must exactly match requested artifacts"
            )
        expected_manifest_sha256 = _collection_observation_manifest_sha256(
            engine=self.engine,
            backend=self.backend,
            target=self.target,
            resolved_remote_workdir=self.resolved_remote_workdir,
            requested_artifacts=self.requested_artifacts,
        )
        if self.manifest_sha256 != expected_manifest_sha256:
            raise ValueError("collection observation manifest digest mismatch")
        expected_result_sha256 = _collection_observation_result_sha256(
            manifest_sha256=expected_manifest_sha256,
            artifacts=self.artifacts,
        )
        if self.collection_result_sha256 != expected_result_sha256:
            raise ValueError("collection result digest mismatch")
        return self


class RemoteCollectionSourceBindingV1(_FrozenModel):
    """The exact run, collection plan, location, and bytes being attested."""

    project_ref: DomainRef
    task_ref: DomainRef
    run_ref: DomainRef
    execution_attempt_ref: DomainRef
    calculation_ref: DomainRef | None = None
    job_ref: DomainRef | None = None
    runner_profile_ref: str = Field(min_length=1)
    runner_identity: str = Field(min_length=1)
    target: str = Field(min_length=1)
    resolved_remote_workdir: str = Field(min_length=1)
    collection_request_ref: DomainRef
    collection_package_ref: DomainRef
    collection_result_sha256: str = Field(pattern=_SHA256_PATTERN)
    manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    artifacts: tuple[RemoteCollectionArtifactV1, ...] = Field(min_length=1)

    @field_validator("collection_result_sha256", "manifest_sha256")
    @classmethod
    def normalize_digest(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_binding(self) -> Self:
        if self.project_ref.ref_type != "project":
            raise ValueError("remote collection project_ref type mismatch")
        if self.task_ref.ref_type != "task":
            raise ValueError("remote collection task_ref type mismatch")
        if self.run_ref.ref_type not in {"run", "run_handle"}:
            raise ValueError("remote collection run_ref type mismatch")
        if self.execution_attempt_ref.ref_id != self.run_ref.ref_id:
            raise ValueError("remote collection execution attempt must match run")
        if self.execution_attempt_ref.ref_type not in {"run", "run_handle", "execution_attempt"}:
            raise ValueError("remote collection execution attempt type mismatch")
        if self.calculation_ref is None and self.job_ref is None:
            raise ValueError("remote collection calculation or job identity is required")
        if self.collection_request_ref.ref_type != "collection_request":
            raise ValueError("remote collection request ref type mismatch")
        if self.collection_package_ref.ref_type != "collection_package":
            raise ValueError("remote collection package ref type mismatch")
        if self.calculation_ref is not None and self.calculation_ref.ref_type != "calculation":
            raise ValueError("remote collection calculation ref type mismatch")
        if self.job_ref is not None and self.job_ref.ref_type != "job":
            raise ValueError("remote collection job ref type mismatch")
        workdir = self.resolved_remote_workdir.replace("\\", "/")
        parts = PurePosixPath(workdir).parts
        if not workdir.startswith("/") or any(part in {".", ".."} for part in parts):
            raise ValueError("remote collection workdir must be an absolute normalized POSIX path")
        if "//" in workdir or not parts or parts[0] != "/":
            raise ValueError("remote collection workdir must be an absolute normalized POSIX path")
        names = tuple(artifact.name for artifact in self.artifacts)
        ids = tuple(artifact.artifact_id for artifact in self.artifacts)
        if len(set(names)) != len(names) or len(set(ids)) != len(ids):
            raise ValueError("remote collection artifacts must be unique")
        if names != tuple(sorted(names)):
            raise ValueError("remote collection artifacts must be sorted by name")
        return self


class RemoteCollectionSourceAttestationClaimsV1(_FrozenModel):
    contract_version: str = REMOTE_COLLECTION_SOURCE_ATTESTATION_CONTRACT_VERSION
    binding: RemoteCollectionSourceBindingV1
    issuer_authority_ref: DomainRef
    issuer_key_id: str = Field(pattern=_ED25519_KEY_ID_PATTERN)
    issued_at: datetime
    expires_at: datetime
    revocation_ref: DomainRef | None = None

    @model_validator(mode="after")
    def validate_claims(self) -> Self:
        if self.contract_version != REMOTE_COLLECTION_SOURCE_ATTESTATION_CONTRACT_VERSION:
            raise ValueError("remote collection attestation contract version mismatch")
        if self.issuer_authority_ref.ref_type != "collection_source_authority":
            raise ValueError("remote collection issuer authority type mismatch")
        if self.issued_at.tzinfo is None or self.issued_at.utcoffset() is None:
            raise ValueError("remote collection issued_at must be timezone-aware")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("remote collection expires_at must be timezone-aware")
        if self.expires_at <= self.issued_at:
            raise ValueError("remote collection attestation must expire after issue")
        if self.revocation_ref is not None and self.revocation_ref.ref_type != "source_revocation":
            raise ValueError("remote collection revocation ref type mismatch")
        return self


class RemoteCollectionSourceAttestationV1(_FrozenModel):
    contract_version: str = REMOTE_COLLECTION_SOURCE_ATTESTATION_CONTRACT_VERSION
    attestation_id: str = Field(min_length=1)
    payload_sha256: str = Field(pattern=_SHA256_PATTERN)
    claims: RemoteCollectionSourceAttestationClaimsV1
    signature_b64: str = Field(min_length=1)

    @classmethod
    def issue(
        cls,
        *,
        claims: RemoteCollectionSourceAttestationClaimsV1,
        signature_b64: str,
    ) -> Self:
        checked_claims = RemoteCollectionSourceAttestationClaimsV1.model_validate(
            claims.model_dump(mode="python")
        )
        payload_sha256 = remote_collection_attestation_payload_sha256(checked_claims)
        return cls(
            attestation_id=f"remote-collection-attestation.{payload_sha256}",
            payload_sha256=payload_sha256,
            claims=checked_claims,
            signature_b64=signature_b64,
        )

    @field_validator("payload_sha256")
    @classmethod
    def normalize_payload_sha256(cls, value: str) -> str:
        return value.lower()

    @field_validator("signature_b64")
    @classmethod
    def validate_signature(cls, value: str) -> str:
        try:
            signature = base64.b64decode(value.encode("ascii"), validate=True)
        except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
            raise ValueError("remote collection signature is not valid base64") from exc
        if len(signature) != 64:
            raise ValueError("remote collection Ed25519 signature must contain 64 bytes")
        return value

    @model_validator(mode="after")
    def validate_attestation(self) -> Self:
        if self.contract_version != REMOTE_COLLECTION_SOURCE_ATTESTATION_CONTRACT_VERSION:
            raise ValueError("remote collection attestation contract version mismatch")
        expected = remote_collection_attestation_payload_sha256(self.claims)
        if self.payload_sha256 != expected:
            raise ValueError("remote collection attestation payload hash mismatch")
        if self.attestation_id != f"remote-collection-attestation.{expected}":
            raise ValueError("remote collection attestation id mismatch")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.attestation_id, ref_type="remote_collection_attestation_v1")


class RemoteCollectionSourceVerificationBlockerCode(StrEnum):
    AUTHORITY_UNTRUSTED = "authority_untrusted"
    AUTHORITY_KEY_UNTRUSTED = "authority_key_untrusted"
    AUTHORITY_KEY_REVOKED = "authority_key_revoked"
    ATTESTATION_REVOKED = "attestation_revoked"
    SIGNATURE_INVALID = "signature_invalid"
    BINDING_MISMATCH = "binding_mismatch"
    ATTESTATION_NOT_YET_VALID = "attestation_not_yet_valid"
    ATTESTATION_EXPIRED = "attestation_expired"
    VALIDITY_WINDOW_EXCEEDED = "validity_window_exceeded"


class RemoteCollectionSourceVerificationRequestV1(_FrozenModel):
    request_id: str = Field(min_length=1)
    expected_binding: RemoteCollectionSourceBindingV1
    attestation: RemoteCollectionSourceAttestationV1
    verified_at: datetime

    @model_validator(mode="after")
    def validate_request(self) -> Self:
        if self.verified_at.tzinfo is None or self.verified_at.utcoffset() is None:
            raise ValueError("remote collection verified_at must be timezone-aware")
        return self


class RemoteCollectionSourceVerificationStatus(StrEnum):
    VERIFIED = "verified"
    REJECTED = "rejected"


class RemoteCollectionSourceVerificationV1(_FrozenModel):
    contract_version: str = REMOTE_COLLECTION_SOURCE_VERIFICATION_CONTRACT_VERSION
    verification_id: str = Field(min_length=1)
    request_sha256: str = Field(pattern=_SHA256_PATTERN)
    request: RemoteCollectionSourceVerificationRequestV1
    verifier_ref: DomainRef
    status: RemoteCollectionSourceVerificationStatus
    blockers: tuple[RemoteCollectionSourceVerificationBlockerCode, ...] = ()
    source_issuance_authenticated: bool = False

    @classmethod
    def issue(
        cls,
        *,
        request: RemoteCollectionSourceVerificationRequestV1,
        verifier_ref: DomainRef,
        status: RemoteCollectionSourceVerificationStatus,
        blockers: tuple[RemoteCollectionSourceVerificationBlockerCode, ...],
    ) -> Self:
        checked = RemoteCollectionSourceVerificationRequestV1.model_validate(
            request.model_dump(mode="python")
        )
        normalized = tuple(dict.fromkeys(blockers))
        request_sha256 = remote_collection_verification_request_sha256(checked)
        digest = _verification_sha256(
            request_sha256=request_sha256,
            verifier_ref=verifier_ref,
            status=status,
            blockers=normalized,
        )
        return cls(
            verification_id=f"remote-collection-verification.{digest}",
            request_sha256=request_sha256,
            request=checked,
            verifier_ref=verifier_ref,
            status=status,
            blockers=normalized,
            source_issuance_authenticated=status
            is RemoteCollectionSourceVerificationStatus.VERIFIED,
        )

    @model_validator(mode="after")
    def validate_verification(self) -> Self:
        if self.contract_version != REMOTE_COLLECTION_SOURCE_VERIFICATION_CONTRACT_VERSION:
            raise ValueError("remote collection verification contract version mismatch")
        if self.verifier_ref.ref_type != "collection_source_verifier":
            raise ValueError("remote collection verifier ref type mismatch")
        expected = remote_collection_verification_request_sha256(self.request)
        if self.request_sha256 != expected:
            raise ValueError("remote collection verification request hash mismatch")
        digest = _verification_sha256(
            request_sha256=expected,
            verifier_ref=self.verifier_ref,
            status=self.status,
            blockers=self.blockers,
        )
        if self.verification_id != f"remote-collection-verification.{digest}":
            raise ValueError("remote collection verification id mismatch")
        if self.status is RemoteCollectionSourceVerificationStatus.VERIFIED:
            if self.blockers or not self.source_issuance_authenticated:
                raise ValueError("verified collection source cannot contain blockers")
        elif not self.blockers or self.source_issuance_authenticated:
            raise ValueError("rejected collection source requires blockers")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.verification_id, ref_type="remote_collection_verification_v1")


class RemoteCollectionSourceVerifierPort(Protocol):
    def verify(
        self,
        request: RemoteCollectionSourceVerificationRequestV1,
    ) -> RemoteCollectionSourceVerificationV1: ...


def remote_collection_attestation_payload_bytes(
    claims: RemoteCollectionSourceAttestationClaimsV1,
) -> bytes:
    checked = RemoteCollectionSourceAttestationClaimsV1.model_validate(
        claims.model_dump(mode="python")
    )
    return _canonical_json_bytes(checked.model_dump(mode="json"))


def remote_collection_attestation_payload_sha256(
    claims: RemoteCollectionSourceAttestationClaimsV1,
) -> str:
    return sha256(remote_collection_attestation_payload_bytes(claims)).hexdigest()


def remote_collection_verification_request_sha256(
    request: RemoteCollectionSourceVerificationRequestV1,
) -> str:
    checked = RemoteCollectionSourceVerificationRequestV1.model_validate(
        request.model_dump(mode="python")
    )
    return sha256(_canonical_json_bytes(checked.model_dump(mode="json"))).hexdigest()


def _verification_sha256(
    *,
    request_sha256: str,
    verifier_ref: DomainRef,
    status: RemoteCollectionSourceVerificationStatus,
    blockers: tuple[RemoteCollectionSourceVerificationBlockerCode, ...],
) -> str:
    return sha256(
        _canonical_json_bytes(
            {
                "blockers": [blocker.value for blocker in blockers],
                "contract_version": REMOTE_COLLECTION_SOURCE_VERIFICATION_CONTRACT_VERSION,
                "request_sha256": request_sha256,
                "status": status.value,
                "verifier_ref": verifier_ref.model_dump(mode="json"),
            }
        )
    ).hexdigest()


def _validate_collection_artifact_name(name: str) -> None:
    if re.fullmatch(
        r"[0-9]{2,3}/(?:POSCAR|CONTCAR|OUTCAR|OSZICAR|vasprun\.xml|vasp\.err)", name
    ):
        return
    if name != PurePosixPath(name).name or name in {".", ".."}:
        raise ValueError("remote collection artifact name must be a safe basename")
    if "/" in name or "\\" in name:
        raise ValueError("remote collection artifact name must not contain a path")


_ObservationModelT = TypeVar("_ObservationModelT", bound="_FrozenModel")


def _validated_observation_model(
    model_type: type[_ObservationModelT], value: object
) -> _ObservationModelT:
    raw = value.model_dump(mode="python") if isinstance(value, BaseModel) else value
    return model_type.model_validate(raw)


def _collection_observation_manifest_sha256(
    *,
    engine: str,
    backend: str,
    target: str,
    resolved_remote_workdir: str,
    requested_artifacts: Sequence[RemoteCollectionObservationArtifactRequestV1],
) -> str:
    payload = {
        "backend": backend,
        "contract_version": REMOTE_COLLECTION_OBSERVATION_CONTRACT_VERSION,
        "engine": engine,
        "requested_artifacts": [item.model_dump(mode="json") for item in requested_artifacts],
        "resolved_remote_workdir": resolved_remote_workdir,
        "target": target,
    }
    return sha256(_canonical_json_bytes(payload)).hexdigest()


def _collection_observation_result_sha256(
    *,
    manifest_sha256: str,
    artifacts: Sequence[RemoteCollectionObservedArtifactV1],
) -> str:
    return sha256(
        _canonical_json_bytes(
            {
                "artifacts": [item.model_dump(mode="json") for item in artifacts],
                "contract_version": REMOTE_COLLECTION_OBSERVATION_CONTRACT_VERSION,
                "manifest_sha256": manifest_sha256,
            }
        )
    ).hexdigest()


def _canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")


__all__ = [
    "REMOTE_COLLECTION_OBSERVATION_CONTRACT_VERSION",
    "REMOTE_COLLECTION_SOURCE_ATTESTATION_CONTRACT_VERSION",
    "REMOTE_COLLECTION_SOURCE_VERIFICATION_CONTRACT_VERSION",
    "RemoteCollectionArtifactV1",
    "RemoteCollectionObservationArtifactRequestV1",
    "RemoteCollectionObservationV1",
    "RemoteCollectionObservedArtifactV1",
    "RemoteCollectionSourceAttestationClaimsV1",
    "RemoteCollectionSourceAttestationV1",
    "RemoteCollectionSourceBindingV1",
    "RemoteCollectionSourceVerificationBlockerCode",
    "RemoteCollectionSourceVerificationRequestV1",
    "RemoteCollectionSourceVerificationStatus",
    "RemoteCollectionSourceVerificationV1",
    "RemoteCollectionSourceVerifierPort",
    "remote_collection_attestation_payload_bytes",
    "remote_collection_attestation_payload_sha256",
    "remote_collection_verification_request_sha256",
]
