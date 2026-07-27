from __future__ import annotations

import json
from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from typing import Protocol, Self, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.contracts import (
    DomainRef,
    RemoteExecutionBindingV1,
    RunHandle,
)

JOB_START_MANIFEST_VERIFICATION_CONTRACT_VERSION = (
    "chem_compute_core.job_start_manifest_verification.v1"
)


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class JobStartManifestVerificationStatus(StrEnum):
    VERIFIED = "verified"
    REJECTED = "rejected"


class JobStartManifestVerificationBlockerCode(StrEnum):
    MANIFEST_DRIFT = "manifest_drift"
    JOB_BINDING_MISMATCH = "job_binding_mismatch"
    REMOTE_WORKDIR_MISMATCH = "remote_workdir_mismatch"
    VERIFIER_MISMATCH = "verifier_mismatch"
    OBSERVATION_UNTRUSTED = "observation_untrusted"


class JobStartManifestVerificationRequestV1(_FrozenModel):
    contract_version: str = JOB_START_MANIFEST_VERIFICATION_CONTRACT_VERSION
    request_id: str = Field(min_length=1)
    run_handle: RunHandle
    expected_binding: RemoteExecutionBindingV1
    requested_at: datetime

    @model_validator(mode="after")
    def validate_request(self) -> Self:
        if self.contract_version != JOB_START_MANIFEST_VERIFICATION_CONTRACT_VERSION:
            raise ValueError("job-start verification contract version mismatch")
        if self.run_handle.external_id is None:
            raise ValueError("job-start verification requires a scheduler job id")
        if self.run_handle.remote_execution_binding != self.expected_binding:
            raise ValueError("job-start verification run binding mismatch")
        if self.run_handle.runner_profile_id != self.expected_binding.runner_profile_ref:
            raise ValueError("job-start verification runner profile mismatch")
        _require_aware(self.requested_at, "requested_at")
        return self


class JobStartManifestVerificationV1(_FrozenModel):
    contract_version: str = JOB_START_MANIFEST_VERIFICATION_CONTRACT_VERSION
    request: JobStartManifestVerificationRequestV1
    request_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    verifier_ref: DomainRef
    status: JobStartManifestVerificationStatus
    scheduler_job_id: str = Field(min_length=1)
    remote_workdir: str = Field(min_length=1)
    expected_manifest_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    observed_manifest_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    observed_at: datetime
    blockers: tuple[JobStartManifestVerificationBlockerCode, ...] = ()

    @classmethod
    def issue(
        cls,
        *,
        request: JobStartManifestVerificationRequestV1,
        verifier_ref: DomainRef,
        observed_manifest_sha256: str,
        observed_at: datetime,
        status: JobStartManifestVerificationStatus,
        blockers: tuple[JobStartManifestVerificationBlockerCode, ...] = (),
    ) -> JobStartManifestVerificationV1:
        checked = JobStartManifestVerificationRequestV1.model_validate(
            request.model_dump(mode="python")
        )
        return cls(
            request=checked,
            request_sha256=job_start_manifest_verification_request_sha256(checked),
            verifier_ref=verifier_ref,
            status=status,
            scheduler_job_id=checked.run_handle.external_id or "",
            remote_workdir=checked.expected_binding.remote_workdir,
            expected_manifest_sha256=checked.expected_binding.staged_manifest_sha256,
            observed_manifest_sha256=observed_manifest_sha256.lower(),
            observed_at=observed_at,
            blockers=blockers,
        )

    @model_validator(mode="after")
    def validate_result(self) -> Self:
        if self.contract_version != JOB_START_MANIFEST_VERIFICATION_CONTRACT_VERSION:
            raise ValueError("job-start verification result contract version mismatch")
        if self.request_sha256 != job_start_manifest_verification_request_sha256(self.request):
            raise ValueError("job-start verification request hash mismatch")
        binding = self.request.expected_binding
        if self.verifier_ref != binding.job_start_verifier_ref:
            raise ValueError("job-start manifest verifier mismatch")
        if self.scheduler_job_id != self.request.run_handle.external_id:
            raise ValueError("job-start scheduler job binding mismatch")
        if self.remote_workdir != binding.remote_workdir:
            raise ValueError("job-start remote workdir mismatch")
        if self.expected_manifest_sha256 != binding.staged_manifest_sha256:
            raise ValueError("job-start expected manifest mismatch")
        _require_aware(self.observed_at, "observed_at")
        if self.observed_at < self.request.requested_at:
            raise ValueError("job-start observation predates its request")
        if self.status is JobStartManifestVerificationStatus.VERIFIED:
            if self.blockers:
                raise ValueError("verified job-start observation cannot have blockers")
            if self.observed_manifest_sha256 != self.expected_manifest_sha256:
                raise ValueError("verified job-start manifest does not match expected manifest")
        elif not self.blockers:
            raise ValueError("rejected job-start observation requires blockers")
        return self


@runtime_checkable
class JobStartManifestVerifierPort(Protocol):
    verifier_ref: DomainRef

    def verify(
        self,
        request: JobStartManifestVerificationRequestV1,
    ) -> JobStartManifestVerificationV1: ...


def job_start_manifest_verification_request_sha256(
    request: JobStartManifestVerificationRequestV1,
) -> str:
    checked = JobStartManifestVerificationRequestV1.model_validate(
        request.model_dump(mode="python")
    )
    return sha256(
        json.dumps(
            checked.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


def _require_aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")


__all__ = [
    "JOB_START_MANIFEST_VERIFICATION_CONTRACT_VERSION",
    "JobStartManifestVerificationBlockerCode",
    "JobStartManifestVerificationRequestV1",
    "JobStartManifestVerificationStatus",
    "JobStartManifestVerificationV1",
    "JobStartManifestVerifierPort",
    "job_start_manifest_verification_request_sha256",
]
