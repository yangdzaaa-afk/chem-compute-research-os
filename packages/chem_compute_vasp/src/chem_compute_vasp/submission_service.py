from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from pathlib import Path
from typing import Protocol

from chem_compute_core.contracts import (
    ComputeAuthorization,
    DomainRef,
    ExecutionPackage,
    GateStatus,
    MaterializedInputBundle,
    RunnerPort,
    RunnerSubmitRequest,
    RunnerSubmitResult,
)
from chem_compute_core.final_input_approval import FinalInputApprovalV2
from chem_compute_core.production_isolation import (
    ProductionIsolationAttestationV1,
    ProductionIsolationBindingV1,
    ProductionIsolationRequirementV1,
    ProductionIsolationVerificationRequestV1,
    ProductionIsolationVerificationV1,
    ProductionIsolationVerifierPort,
)
from chem_compute_core.submission_gate import (
    SubmissionGateStatus,
    SubmissionGateV3,
    SubmissionGateV3Request,
    SubmissionInputManifest,
    TrustedSubmissionReadback,
    evaluate_submission_gate_v3,
)
from chem_compute_core.submission_saga import (
    SubmissionSagaV3AdvanceRequest,
    SubmissionSagaV3Projection,
    SubmissionSagaV3State,
    SubmissionSagaV3Step,
    advance_submission_saga_v3,
    empty_submission_saga_v3,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_vasp.final_input_approval import (
    validate_vasp_submission_approval_v2,
)
from chem_compute_vasp.task_families import QualificationBoundaryError

VASP_SUBMISSION_SERVICE_CONTRACT_VERSION = "chem_compute_vasp.submission_service.v2"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class VaspSubmissionLocatorRequest(_FrozenModel):
    request_id: str = Field(min_length=1)
    submission_locator: str = Field(min_length=1)
    submission_ref: DomainRef

    @model_validator(mode="after")
    def validate_locator(self) -> VaspSubmissionLocatorRequest:
        if not self.request_id.strip() or not self.submission_locator.strip():
            raise ValueError("VASP submission request requires locator and request id")
        return self


class VaspResolvedSubmission(_FrozenModel):
    request_locator: str = Field(min_length=1)
    request_ref: DomainRef
    source_locator: Path
    source_ref: DomainRef
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    final_input_approval: FinalInputApprovalV2
    expected_local_manifest: SubmissionInputManifest
    authorization: ComputeAuthorization
    runner_profile_ref: str = Field(min_length=1)
    ticket_runner_profile_ref: str = Field(min_length=1)
    fencing_token: int | None = Field(default=None, ge=1)
    highest_fencing_token: int | None = Field(default=None, ge=1)
    parent_ready: bool
    active_duplicate: bool
    requested_cpus: int = Field(ge=1)
    budget_cpus: int = Field(ge=1)
    authority_fresh: bool
    runtime_fresh: bool
    profile_fresh: bool
    production_isolation_requirement: ProductionIsolationRequirementV1 | None = None
    execution_package: ExecutionPackage
    input_bundle: MaterializedInputBundle

    @model_validator(mode="after")
    def validate_resolution(self) -> VaspResolvedSubmission:
        if not self.source_locator.is_absolute():
            raise ValueError("resolved VASP source locator must be absolute")
        if self.request_ref != self.source_ref:
            raise ValueError("resolved VASP source ref must bind the caller ref")
        if Path(self.request_locator) != self.source_locator:
            raise ValueError("resolved VASP source locator must bind the caller locator")
        if self.input_bundle.workdir != self.source_locator:
            raise ValueError("resolved VASP input bundle must bind the source locator")
        if self.source_ref not in self.execution_package.materialized_input_refs:
            raise ValueError("resolved VASP execution package must bind the source ref")
        if self.execution_package.runner_profile_ref != self.runner_profile_ref:
            raise ValueError("resolved VASP execution package runner profile mismatch")
        if self.execution_package.authorization_ticket_ref != self.authorization.ref():
            raise ValueError("resolved VASP execution package authorization mismatch")
        if self.runner_profile_ref not in self.authorization.allowed_runner_profiles:
            raise ValueError("resolved VASP runner profile is not authorized")
        if "vasp.default" not in self.authorization.allowed_plugins:
            raise ValueError("resolved VASP engine plugin is not authorized")
        return self


class VaspStagingResult(_FrozenModel):
    staged_locator: Path
    staged_ref: DomainRef
    manifest: SubmissionInputManifest
    production_isolation_attestation: ProductionIsolationAttestationV1 | None = None

    @model_validator(mode="after")
    def validate_staging_result(self) -> VaspStagingResult:
        if not self.staged_locator.is_absolute():
            raise ValueError("VASP staged locator must be absolute")
        if self.staged_ref.ref_type != "immutable_vasp_staging":
            raise ValueError("VASP staged ref type mismatch")
        attestation = self.production_isolation_attestation
        if attestation is not None:
            binding = attestation.claims.binding
            if (
                binding.manifest_sha256 != self.manifest.content_sha256
                or binding.namespace != self.manifest.namespace
                or binding.staged_ref != self.staged_ref
            ):
                raise ValueError("VASP staging attestation binding mismatch")
        return self


class VaspSubmissionStatus(StrEnum):
    BLOCKED = "blocked"
    SUBMISSION_RESULT_UNKNOWN = "submission_result_unknown"
    EVIDENCE_RECORDED = "evidence_recorded"
    FAILED_AFTER_SUBMIT = "failed_after_submit"


class VaspSubmissionEvidence(_FrozenModel):
    request_ref: DomainRef
    gate: SubmissionGateV3
    runner_result: RunnerSubmitResult
    saga: SubmissionSagaV3Projection
    scheduler_job_id: str = Field(min_length=1)
    recorded_at: datetime


class VaspSubmissionResult(_FrozenModel):
    contract_version: str = VASP_SUBMISSION_SERVICE_CONTRACT_VERSION
    request: VaspSubmissionLocatorRequest
    status: VaspSubmissionStatus
    saga: SubmissionSagaV3Projection
    blockers: tuple[str, ...] = ()
    gate: SubmissionGateV3 | None = None
    runner_result: RunnerSubmitResult | None = None
    evidence_ref: str | None = None
    scheduler_job_id: str | None = None
    failure_reason: str | None = None
    submission_attempted: bool = False
    submission_performed: bool = False
    resubmission_permitted: bool = True
    can_promote_to_success: bool = False
    can_release_claim: bool = False

    @model_validator(mode="after")
    def validate_result(self) -> VaspSubmissionResult:
        if self.contract_version != VASP_SUBMISSION_SERVICE_CONTRACT_VERSION:
            raise ValueError("VASP submission service contract version mismatch")
        if self.submission_performed != self.saga.submission_performed:
            raise ValueError("VASP submission result side-effect state mismatch")
        if self.submission_attempted != self.saga.submission_attempted:
            raise ValueError("VASP submission result attempt state mismatch")
        if self.resubmission_permitted != self.saga.resubmission_permitted:
            raise ValueError("VASP submission result retry state mismatch")
        if self.can_promote_to_success or self.can_release_claim:
            raise ValueError("VASP submission service cannot promote science or claims")
        if self.status is VaspSubmissionStatus.BLOCKED:
            if not self.blockers or self.runner_result is not None:
                raise ValueError("blocked VASP submission result is inconsistent")
        elif self.status is VaspSubmissionStatus.SUBMISSION_RESULT_UNKNOWN:
            if (
                self.saga.state is not SubmissionSagaV3State.SUBMISSION_RESULT_UNKNOWN
                or not self.failure_reason
                or not self.submission_attempted
                or self.submission_performed
                or self.resubmission_permitted
                or self.scheduler_job_id is not None
                or self.evidence_ref is not None
            ):
                raise ValueError("unknown VASP submission result is inconsistent")
        elif self.status is VaspSubmissionStatus.EVIDENCE_RECORDED:
            if (
                self.saga.state is not SubmissionSagaV3State.EVIDENCE_RECORDED
                or self.runner_result is None
                or not self.evidence_ref
                or not self.scheduler_job_id
            ):
                raise ValueError("recorded VASP submission result is incomplete")
        elif self.status is VaspSubmissionStatus.FAILED_AFTER_SUBMIT and (
            self.saga.state is not SubmissionSagaV3State.FAILED_AFTER_SUBMIT
            or not self.scheduler_job_id
            or not self.failure_reason
        ):
            raise ValueError("failed-after-submit VASP result is incomplete")
        return self


class VaspSubmissionResolverPort(Protocol):
    def resolve(
        self,
        request: VaspSubmissionLocatorRequest,
    ) -> VaspResolvedSubmission: ...


class VaspSubmissionStagingPort(Protocol):
    expected_staged_manifest: SubmissionInputManifest

    def read_local(
        self,
        *,
        source_locator: Path,
        source_ref: DomainRef,
    ) -> TrustedSubmissionReadback: ...

    def stage(
        self,
        *,
        source_locator: Path,
        source_ref: DomainRef,
    ) -> object: ...

    def readback(self, *, staged_locator: Path) -> TrustedSubmissionReadback: ...


class VaspSubmissionEvidencePort(Protocol):
    def record(self, evidence: VaspSubmissionEvidence) -> str: ...


class VaspSubmissionService:
    def __init__(
        self,
        *,
        resolver: VaspSubmissionResolverPort,
        staging: VaspSubmissionStagingPort,
        runner: RunnerPort,
        evidence_writer: VaspSubmissionEvidencePort,
        production_isolation_verifier: ProductionIsolationVerifierPort | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._resolver = resolver
        self._staging = staging
        self._runner = runner
        self._evidence_writer = evidence_writer
        self._production_isolation_verifier = production_isolation_verifier
        self._clock = clock or (lambda: datetime.now(UTC))
        self._terminal_results: dict[tuple[str, str], VaspSubmissionResult] = {}

    def submit(
        self,
        request: VaspSubmissionLocatorRequest,
    ) -> VaspSubmissionResult:
        checked_request = VaspSubmissionLocatorRequest.model_validate(
            request.model_dump(mode="python")
        )
        resolved = VaspResolvedSubmission.model_validate(
            self._resolver.resolve(checked_request).model_dump(mode="python")
        )
        submission_key = (resolved.campaign_id, resolved.task_key)
        previous_result = self._terminal_results.get(submission_key)
        if previous_result is not None:
            return previous_result
        saga = empty_submission_saga_v3(
            campaign_id=resolved.campaign_id,
            task_key=resolved.task_key,
        )
        resolution_blockers = _resolution_blockers(checked_request, resolved)
        approval_gate = validate_vasp_submission_approval_v2(
            resolved.expected_local_manifest,
            resolved.final_input_approval,
        )
        if approval_gate.status is not GateStatus.PASS:
            resolution_blockers.extend(approval_gate.blockers)
        runner_profile = getattr(self._runner, "profile_id", None)
        if runner_profile != resolved.runner_profile_ref:
            resolution_blockers.append("runner_profile_mismatch")

        expected_staged_manifest = SubmissionInputManifest.model_validate(
            self._staging.expected_staged_manifest.model_dump(mode="python")
        )
        if _manifest_file_hashes(expected_staged_manifest) != _manifest_file_hashes(
            resolved.expected_local_manifest
        ):
            resolution_blockers.append("expected_staged_manifest_mismatch")
        if resolution_blockers:
            return _submission_result(
                request=checked_request,
                status=VaspSubmissionStatus.BLOCKED,
                saga=saga,
                blockers=resolution_blockers,
            )

        local_readback = TrustedSubmissionReadback.model_validate(
            self._staging.read_local(
                source_locator=resolved.source_locator,
                source_ref=resolved.source_ref,
            ).model_dump(mode="python")
        )
        saga = self._advance(
            saga,
            resolved,
            step=SubmissionSagaV3Step.LOCAL_READBACK,
            sequence=1,
            staged_manifest_sha256=expected_staged_manifest.content_sha256,
            payload=local_readback,
        )

        staged = _coerce_staging_result(
            self._staging.stage(
                source_locator=resolved.source_locator,
                source_ref=resolved.source_ref,
            )
        )
        saga = self._advance(
            saga,
            resolved,
            step=SubmissionSagaV3Step.STAGE_INPUTS,
            sequence=2,
            staged_manifest_sha256=expected_staged_manifest.content_sha256,
            payload=staged,
        )
        if staged.manifest != expected_staged_manifest:
            saga = self._compensate(
                saga,
                resolved,
                sequence=3,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                failure_reason="staged_manifest_contract_mismatch",
            )
            return _submission_result(
                request=checked_request,
                status=VaspSubmissionStatus.BLOCKED,
                saga=saga,
                blockers=["staged_manifest_contract_mismatch"],
            )

        staged_readback = TrustedSubmissionReadback.model_validate(
            self._staging.readback(staged_locator=staged.staged_locator).model_dump(mode="python")
        )
        saga = self._advance(
            saga,
            resolved,
            step=SubmissionSagaV3Step.STAGED_READBACK,
            sequence=3,
            staged_manifest_sha256=expected_staged_manifest.content_sha256,
            payload=staged_readback,
        )
        requested_at = _utc_timestamp(self._clock())
        production_isolation_verification = self._verify_production_isolation(
            checked_request=checked_request,
            resolved=resolved,
            staged=staged,
            staged_readback=staged_readback,
            verified_at=requested_at,
        )
        gate = evaluate_submission_gate_v3(
            SubmissionGateV3Request(
                campaign_id=resolved.campaign_id,
                task_key=resolved.task_key,
                requested_at=requested_at,
                authorization_ref=resolved.authorization.authorization_id,
                runner_profile_ref=resolved.runner_profile_ref,
                ticket_runner_profile_ref=resolved.ticket_runner_profile_ref,
                fencing_token=resolved.fencing_token,
                highest_fencing_token=resolved.highest_fencing_token,
                parent_ready=resolved.parent_ready,
                active_duplicate=resolved.active_duplicate,
                requested_cpus=resolved.requested_cpus,
                budget_cpus=resolved.budget_cpus,
                expected_restart_hash=expected_staged_manifest.restart_sha256,
                expected_script_hash=expected_staged_manifest.script_sha256,
                expected_input_hashes=tuple(
                    item for item in expected_staged_manifest.files if item.label != "submit.sh"
                ),
                purpose=resolved.purpose,
                final_input_approval=resolved.final_input_approval,
                expected_local_manifest=resolved.expected_local_manifest,
                local_readback=local_readback,
                expected_staged_manifest=expected_staged_manifest,
                expected_staged_ref=staged.staged_ref,
                staged_readback=staged_readback,
                production_isolation_requirement=resolved.production_isolation_requirement,
                production_isolation_verification=production_isolation_verification,
                authority_fresh=resolved.authority_fresh,
                runtime_fresh=resolved.runtime_fresh,
                profile_fresh=resolved.profile_fresh,
            )
        )
        if gate.status is not SubmissionGateStatus.ADMITTED:
            blocker_values = [blocker.value for blocker in gate.blockers]
            saga = self._compensate(
                saga,
                resolved,
                sequence=4,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                failure_reason="submission_gate_blocked:" + ",".join(blocker_values),
            )
            return _submission_result(
                request=checked_request,
                status=VaspSubmissionStatus.BLOCKED,
                saga=saga,
                blockers=blocker_values,
                gate=gate,
            )

        saga = self._advance(
            saga,
            resolved,
            step=SubmissionSagaV3Step.FINAL_ADMIT,
            sequence=4,
            staged_manifest_sha256=expected_staged_manifest.content_sha256,
            payload=gate,
            gate=gate,
        )
        runner_request = _runner_request(
            checked_request,
            resolved,
            staged,
            admitted_at=gate.admitted_at,
        )
        try:
            raw_runner_result = self._runner.submit(runner_request)
        except Exception as exc:
            failure_reason = f"runner_submit_failed:{type(exc).__name__}"
            saga = self._advance(
                saga,
                resolved,
                step=SubmissionSagaV3Step.SUBMIT_RESULT_UNKNOWN,
                sequence=5,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                payload=failure_reason,
                failure_reason=failure_reason,
            )
            return self._remember_terminal_result(
                submission_key,
                _submission_result(
                    request=checked_request,
                    status=VaspSubmissionStatus.SUBMISSION_RESULT_UNKNOWN,
                    saga=saga,
                    blockers=["submission_result_unknown"],
                    gate=gate,
                    failure_reason=failure_reason,
                ),
            )
        try:
            runner_result = RunnerSubmitResult.model_validate(
                raw_runner_result.model_dump(mode="python")
            )
        except Exception as exc:
            scheduler_job_id = _unvalidated_runner_job_id(raw_runner_result)
            failure_reason = f"runner_submit_result_invalid:{type(exc).__name__}"
            if scheduler_job_id is None:
                saga = self._advance(
                    saga,
                    resolved,
                    step=SubmissionSagaV3Step.SUBMIT_RESULT_UNKNOWN,
                    sequence=5,
                    staged_manifest_sha256=expected_staged_manifest.content_sha256,
                    payload=failure_reason,
                    failure_reason=failure_reason,
                )
                return self._remember_terminal_result(
                    submission_key,
                    _submission_result(
                        request=checked_request,
                        status=VaspSubmissionStatus.SUBMISSION_RESULT_UNKNOWN,
                        saga=saga,
                        blockers=["submission_result_unknown"],
                        gate=gate,
                        failure_reason=failure_reason,
                    ),
                )
            raw_payload = _unvalidated_runner_payload(raw_runner_result)
            saga = self._advance(
                saga,
                resolved,
                step=SubmissionSagaV3Step.SUBMIT,
                sequence=5,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                payload=raw_payload,
                scheduler_job_id=scheduler_job_id,
            )
            saga = self._advance(
                saga,
                resolved,
                step=SubmissionSagaV3Step.BIND_JOB,
                sequence=6,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                payload=raw_payload,
                scheduler_job_id=scheduler_job_id,
            )
            saga = self._compensate(
                saga,
                resolved,
                sequence=7,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                failure_reason=failure_reason,
            )
            return self._remember_terminal_result(
                submission_key,
                _submission_result(
                    request=checked_request,
                    status=VaspSubmissionStatus.FAILED_AFTER_SUBMIT,
                    saga=saga,
                    gate=gate,
                    scheduler_job_id=scheduler_job_id,
                    failure_reason=failure_reason,
                ),
            )
        if runner_result.run_handle is None:
            failure_reason = "runner_submit_missing_run_handle"
            saga = self._advance(
                saga,
                resolved,
                step=SubmissionSagaV3Step.SUBMIT_RESULT_UNKNOWN,
                sequence=5,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                payload=runner_result,
                failure_reason=failure_reason,
            )
            return self._remember_terminal_result(
                submission_key,
                _submission_result(
                    request=checked_request,
                    status=VaspSubmissionStatus.SUBMISSION_RESULT_UNKNOWN,
                    saga=saga,
                    blockers=["submission_result_unknown"],
                    gate=gate,
                    runner_result=runner_result,
                    failure_reason=failure_reason,
                ),
            )
        scheduler_job_id = runner_result.run_handle.external_id or runner_result.run_handle.run_id
        saga = self._advance(
            saga,
            resolved,
            step=SubmissionSagaV3Step.SUBMIT,
            sequence=5,
            staged_manifest_sha256=expected_staged_manifest.content_sha256,
            payload=runner_result,
            scheduler_job_id=scheduler_job_id,
        )
        saga = self._advance(
            saga,
            resolved,
            step=SubmissionSagaV3Step.BIND_JOB,
            sequence=6,
            staged_manifest_sha256=expected_staged_manifest.content_sha256,
            payload=runner_result,
            scheduler_job_id=scheduler_job_id,
        )

        evidence = VaspSubmissionEvidence(
            request_ref=checked_request.submission_ref,
            gate=gate,
            runner_result=runner_result,
            saga=saga,
            scheduler_job_id=scheduler_job_id,
            recorded_at=_utc_timestamp(self._clock()),
        )
        try:
            recorded_evidence_ref = self._evidence_writer.record(evidence)
            if not isinstance(recorded_evidence_ref, str) or not recorded_evidence_ref.strip():
                raise ValueError("VASP submission evidence ref is required")
            evidence_ref = recorded_evidence_ref.strip()
            saga = self._advance(
                saga,
                resolved,
                step=SubmissionSagaV3Step.RECORD_EVIDENCE,
                sequence=7,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                payload=evidence_ref,
                scheduler_job_id=scheduler_job_id,
                evidence_ref=evidence_ref,
            )
        except Exception as exc:
            failure_reason = f"provenance_record_failed:{type(exc).__name__}"
            saga = self._compensate(
                saga,
                resolved,
                sequence=7,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                failure_reason=failure_reason,
            )
            return self._remember_terminal_result(
                submission_key,
                _submission_result(
                    request=checked_request,
                    status=VaspSubmissionStatus.FAILED_AFTER_SUBMIT,
                    saga=saga,
                    gate=gate,
                    runner_result=runner_result,
                    scheduler_job_id=scheduler_job_id,
                    failure_reason=failure_reason,
                ),
            )

        return self._remember_terminal_result(
            submission_key,
            _submission_result(
                request=checked_request,
                status=VaspSubmissionStatus.EVIDENCE_RECORDED,
                saga=saga,
                gate=gate,
                runner_result=runner_result,
                evidence_ref=evidence_ref,
                scheduler_job_id=scheduler_job_id,
            ),
        )

    def _verify_production_isolation(
        self,
        *,
        checked_request: VaspSubmissionLocatorRequest,
        resolved: VaspResolvedSubmission,
        staged: VaspStagingResult,
        staged_readback: TrustedSubmissionReadback,
        verified_at: datetime,
    ) -> ProductionIsolationVerificationV1 | None:
        requirement = resolved.production_isolation_requirement
        attestation = staged.production_isolation_attestation
        verifier = self._production_isolation_verifier
        if requirement is None or attestation is None or verifier is None:
            return None
        request = ProductionIsolationVerificationRequestV1(
            request_id=(
                f"{checked_request.request_id}.production-isolation."
                f"{staged.manifest.content_sha256[:16]}"
            ),
            expected_binding=ProductionIsolationBindingV1(
                campaign_id=resolved.campaign_id,
                task_key=resolved.task_key,
                manifest_sha256=staged.manifest.content_sha256,
                namespace=staged.manifest.namespace,
                staged_ref=staged.staged_ref,
                staged_readback_receipt_id=staged_readback.receipt_id,
                authorization_ref=resolved.authorization.authorization_id,
                runner_profile_ref=resolved.runner_profile_ref,
                requirement=requirement,
            ),
            attestation=attestation,
            verified_at=verified_at,
        )
        try:
            raw_verification = verifier.verify(request)
            return ProductionIsolationVerificationV1.model_validate(
                raw_verification.model_dump(mode="python")
            )
        except Exception:
            return None

    def _remember_terminal_result(
        self,
        submission_key: tuple[str, str],
        result: VaspSubmissionResult,
    ) -> VaspSubmissionResult:
        if result.resubmission_permitted:
            raise QualificationBoundaryError(
                "VASP terminal result cache cannot store a retryable result"
            )
        self._terminal_results[submission_key] = result
        return result

    def _advance(
        self,
        projection: SubmissionSagaV3Projection,
        resolved: VaspResolvedSubmission,
        *,
        step: SubmissionSagaV3Step,
        sequence: int,
        staged_manifest_sha256: str,
        payload: object,
        gate: SubmissionGateV3 | None = None,
        scheduler_job_id: str | None = None,
        evidence_ref: str | None = None,
        failure_reason: str | None = None,
    ) -> SubmissionSagaV3Projection:
        gate_sha = gate.decision_sha256 if gate is not None else None
        result = advance_submission_saga_v3(
            projection,
            SubmissionSagaV3AdvanceRequest(
                campaign_id=resolved.campaign_id,
                task_key=resolved.task_key,
                step=step,
                idempotency_key=f"{resolved.task_key}.{sequence}.{step.value}",
                occurred_at=_utc_timestamp(self._clock()),
                authorization_ref=resolved.authorization.authorization_id,
                runner_profile_ref=resolved.runner_profile_ref,
                staged_manifest_sha256=staged_manifest_sha256,
                payload_sha256=_payload_sha256(payload),
                gate_decision_sha256=gate_sha,
                scheduler_job_id=scheduler_job_id,
                evidence_ref=evidence_ref,
                failure_reason=failure_reason,
            ),
            gate_decision=gate,
        )
        if result.status != "committed" or result.projection is None:
            raise QualificationBoundaryError(
                f"VASP submission saga transition failed: {result.failure_class}"
            )
        return result.projection

    def _compensate(
        self,
        projection: SubmissionSagaV3Projection,
        resolved: VaspResolvedSubmission,
        *,
        sequence: int,
        staged_manifest_sha256: str,
        failure_reason: str,
    ) -> SubmissionSagaV3Projection:
        result = advance_submission_saga_v3(
            projection,
            SubmissionSagaV3AdvanceRequest(
                campaign_id=resolved.campaign_id,
                task_key=resolved.task_key,
                step=SubmissionSagaV3Step.COMPENSATE,
                idempotency_key=(f"{resolved.task_key}.{sequence}.compensate"),
                occurred_at=_utc_timestamp(self._clock()),
                authorization_ref=resolved.authorization.authorization_id,
                runner_profile_ref=resolved.runner_profile_ref,
                staged_manifest_sha256=staged_manifest_sha256,
                payload_sha256=_payload_sha256(failure_reason),
                scheduler_job_id=projection.scheduler_job_id,
                failure_reason=failure_reason,
            ),
        )
        if result.status != "committed" or result.projection is None:
            raise QualificationBoundaryError(
                f"VASP submission saga compensation failed: {result.failure_class}"
            )
        return result.projection


def _resolution_blockers(
    request: VaspSubmissionLocatorRequest,
    resolved: VaspResolvedSubmission,
) -> list[str]:
    blockers: list[str] = []
    if request.submission_locator != resolved.request_locator:
        blockers.append("submission_locator_resolution_mismatch")
    if request.submission_ref != resolved.request_ref:
        blockers.append("submission_ref_resolution_mismatch")
    return blockers


def _manifest_file_hashes(manifest: SubmissionInputManifest) -> dict[str, str]:
    return {binding.label: binding.sha256 for binding in manifest.files}


def _coerce_staging_result(value: object) -> VaspStagingResult:
    try:
        return VaspStagingResult(
            staged_locator=value.staged_locator,
            staged_ref=value.staged_ref,
            manifest=value.manifest,
            production_isolation_attestation=getattr(
                value,
                "production_isolation_attestation",
                None,
            ),
        )
    except (AttributeError, TypeError, ValueError) as exc:
        raise QualificationBoundaryError("invalid VASP staging result") from exc


def _unvalidated_runner_job_id(value: object) -> str | None:
    handle = getattr(value, "run_handle", None)
    if handle is not None:
        for field_name in ("external_id", "run_id"):
            candidate = getattr(handle, field_name, None)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
    try:
        payload = value.model_dump(mode="python")
        handle_payload = payload.get("run_handle")
    except (AttributeError, TypeError, ValueError):
        return None
    if not isinstance(handle_payload, dict):
        return None
    for field_name in ("external_id", "run_id"):
        candidate = handle_payload.get(field_name)
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return None


def _unvalidated_runner_payload(value: object) -> object:
    try:
        return value.model_dump(mode="json")
    except (AttributeError, TypeError, ValueError):
        return {"result_type": type(value).__name__}


def _runner_request(
    request: VaspSubmissionLocatorRequest,
    resolved: VaspResolvedSubmission,
    staged: VaspStagingResult,
    *,
    admitted_at: datetime | None,
) -> RunnerSubmitRequest:
    if admitted_at is None:
        raise QualificationBoundaryError("VASP runner request requires an admitted V3 gate")
    execution_package = resolved.execution_package.model_copy(
        update={"materialized_input_refs": [staged.staged_ref]}
    )
    input_bundle = resolved.input_bundle.model_copy(update={"workdir": staged.staged_locator})
    return RunnerSubmitRequest(
        request_id=f"{request.request_id}.runner-submit",
        execution_package=execution_package,
        input_bundle=input_bundle,
        authorization=resolved.authorization,
        runner_profile_id=resolved.runner_profile_ref,
        requested_at=admitted_at,
    )


def _submission_result(
    *,
    request: VaspSubmissionLocatorRequest,
    status: VaspSubmissionStatus,
    saga: SubmissionSagaV3Projection,
    blockers: list[str] | tuple[str, ...] = (),
    gate: SubmissionGateV3 | None = None,
    runner_result: RunnerSubmitResult | None = None,
    evidence_ref: str | None = None,
    scheduler_job_id: str | None = None,
    failure_reason: str | None = None,
) -> VaspSubmissionResult:
    return VaspSubmissionResult(
        request=request,
        status=status,
        saga=saga,
        blockers=tuple(dict.fromkeys(blockers)),
        gate=gate,
        runner_result=runner_result,
        evidence_ref=evidence_ref,
        scheduler_job_id=scheduler_job_id,
        failure_reason=failure_reason,
        submission_attempted=saga.submission_attempted,
        submission_performed=saga.submission_performed,
        resubmission_permitted=saga.resubmission_permitted,
    )


def _payload_sha256(value: object) -> str:
    if isinstance(value, BaseModel):
        payload: object = value.model_dump(mode="json")
    else:
        payload = value
    return sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            default=str,
        ).encode("utf-8")
    ).hexdigest()


def _utc_timestamp(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


__all__ = [
    "VASP_SUBMISSION_SERVICE_CONTRACT_VERSION",
    "VaspResolvedSubmission",
    "VaspStagingResult",
    "VaspSubmissionEvidence",
    "VaspSubmissionEvidencePort",
    "VaspSubmissionLocatorRequest",
    "VaspSubmissionResolverPort",
    "VaspSubmissionResult",
    "VaspSubmissionService",
    "VaspSubmissionStagingPort",
    "VaspSubmissionStatus",
]
