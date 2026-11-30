from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Any, Literal, Protocol

from chem_compute_core.contracts import (
    ComputeAuthorization,
    DomainRef,
    ExecutionPackage,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    RemoteExecutionBindingV1,
    RunnerPort,
    RunnerSubmitRequest,
    RunnerSubmitResult,
)
from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateStorePort,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from chem_compute_core.final_input_approval import FinalInputApprovalV2
from chem_compute_core.job_start_verification import (
    JobStartManifestVerificationRequestV1,
    JobStartManifestVerificationStatus,
    JobStartManifestVerificationV1,
    JobStartManifestVerifierPort,
)
from chem_compute_core.production_isolation import (
    ProductionIsolationAttestationV1,
    ProductionIsolationBindingV1,
    ProductionIsolationRequirementV1,
    ProductionIsolationVerificationRequestV1,
    ProductionIsolationVerificationV1,
    ProductionIsolationVerifierPort,
)
from chem_compute_core.submission_gate import (
    SubmissionApprovalBindingV1,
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
from chem_compute_vasp.neb_execution_input_approval import (
    VaspNebExecutionInputApprovalV1,
    evaluate_vasp_neb_execution_input_approval,
)
from chem_compute_vasp.task_families import QualificationBoundaryError

VASP_SUBMISSION_SERVICE_CONTRACT_VERSION = "chem_compute_vasp.submission_service.v3"
VASP_SUBMISSION_CHECKPOINT_CONTRACT_VERSION = "chem_compute_vasp.submission_checkpoint.v1"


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
    task_family: Literal["generic", "neb"] = "generic"
    final_input_approval: FinalInputApprovalV2 | None = None
    neb_input_approval: VaspNebExecutionInputApprovalV1 | None = None
    expected_local_manifest: SubmissionInputManifest
    authorization: ComputeAuthorization
    runner_profile_ref: str = Field(min_length=1)
    ticket_runner_profile_ref: str = Field(min_length=1)
    remote_namespace: str = Field(min_length=1)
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
        namespace = PurePosixPath(self.remote_namespace)
        if (
            namespace.is_absolute()
            or "\\" in self.remote_namespace
            or namespace.as_posix() != self.remote_namespace
            or any(part in {"", ".", ".."} for part in namespace.parts)
        ):
            raise ValueError("resolved VASP remote namespace is invalid")
        bundle_paths = {item.relative_path for item in self.input_bundle.file_manifest}
        manifest_paths = {item.label for item in self.expected_local_manifest.files}
        if bundle_paths != manifest_paths:
            raise ValueError("resolved VASP input bundle file set mismatch")
        if self.task_family == "generic":
            if self.final_input_approval is None or self.neb_input_approval is not None:
                raise ValueError("generic VASP submission requires the generic approval only")
        else:
            approval = self.neb_input_approval
            if self.final_input_approval is not None or approval is None:
                raise ValueError("NEB VASP submission requires the NEB approval only")
            if approval.expected_manifest != self.expected_local_manifest:
                raise ValueError("resolved NEB VASP manifest approval mismatch")
            if approval.input_evidence.input_set_ref != self.source_ref:
                raise ValueError("resolved NEB VASP input-set ref mismatch")
            if self.execution_package.node_ref != approval.task_ref:
                raise ValueError("resolved NEB VASP task authority mismatch")
        return self


class VaspStagingResult(_FrozenModel):
    staged_locator: Path
    staged_ref: DomainRef
    manifest: SubmissionInputManifest
    production_isolation_attestation: ProductionIsolationAttestationV1 | None = None
    remote_execution_binding: RemoteExecutionBindingV1 | None = None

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
        remote_binding = self.remote_execution_binding
        if remote_binding is not None:
            if remote_binding.staged_manifest_sha256 != self.manifest.content_sha256:
                raise ValueError("VASP remote execution manifest binding mismatch")
            if (
                remote_binding.namespace != self.manifest.namespace
                or remote_binding.staged_ref != self.staged_ref
            ):
                raise ValueError("VASP remote execution staging binding mismatch")
            if attestation is None:
                raise ValueError("VASP remote execution binding requires an isolation attestation")
            attestation_binding = attestation.claims.binding
            if (
                remote_binding.staged_readback_receipt_id
                != attestation_binding.staged_readback_receipt_id
                or remote_binding.authorization_ref != attestation_binding.authorization_ref
                or remote_binding.runner_profile_ref != attestation_binding.runner_profile_ref
                or remote_binding.service_identity
                != attestation_binding.requirement.service_identity
                or remote_binding.scheduler_identity
                != attestation_binding.requirement.scheduler_identity
            ):
                raise ValueError("VASP remote execution authority binding mismatch")
        return self


class VaspSubmissionStatus(StrEnum):
    BLOCKED = "blocked"
    SUBMISSION_RESULT_UNKNOWN = "submission_result_unknown"
    EVIDENCE_RECORDED = "evidence_recorded"
    JOB_START_VERIFIED = "job_start_verified"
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
    job_start_verification: JobStartManifestVerificationV1 | None = None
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
        elif self.status is VaspSubmissionStatus.JOB_START_VERIFIED:
            if (
                self.saga.state is not SubmissionSagaV3State.JOB_START_VERIFIED
                or self.runner_result is None
                or not self.evidence_ref
                or not self.scheduler_job_id
                or self.job_start_verification is None
                or self.job_start_verification.status
                is not JobStartManifestVerificationStatus.VERIFIED
            ):
                raise ValueError("job-start-verified VASP result is incomplete")
        elif self.status is VaspSubmissionStatus.FAILED_AFTER_SUBMIT and (
            self.saga.state is not SubmissionSagaV3State.FAILED_AFTER_SUBMIT
            or not self.scheduler_job_id
            or not self.failure_reason
        ):
            raise ValueError("failed-after-submit VASP result is incomplete")
        if self.job_start_verification is not None and (
            self.scheduler_job_id != self.job_start_verification.scheduler_job_id
        ):
            raise ValueError("VASP job-start verification scheduler binding mismatch")
        return self


class VaspSubmissionCheckpoint(_FrozenModel):
    contract_version: str = VASP_SUBMISSION_CHECKPOINT_CONTRACT_VERSION
    request: VaspSubmissionLocatorRequest
    saga: SubmissionSagaV3Projection
    gate: SubmissionGateV3
    terminal_result: VaspSubmissionResult | None = None

    @model_validator(mode="after")
    def validate_checkpoint(self) -> VaspSubmissionCheckpoint:
        if self.contract_version != VASP_SUBMISSION_CHECKPOINT_CONTRACT_VERSION:
            raise ValueError("VASP submission checkpoint contract version mismatch")
        if self.gate.status is not SubmissionGateStatus.ADMITTED:
            raise ValueError("VASP durable checkpoint requires an admitted gate")
        if self.gate.request.campaign_id != self.saga.campaign_id:
            raise ValueError("VASP durable checkpoint campaign mismatch")
        if self.gate.request.task_key != self.saga.task_key:
            raise ValueError("VASP durable checkpoint task mismatch")
        if self.terminal_result is None:
            if self.saga.state is not SubmissionSagaV3State.SUBMITTING:
                raise ValueError("nonterminal VASP checkpoint must retain submit intent")
        elif (
            self.terminal_result.request != self.request
            or self.terminal_result.saga != self.saga
            or self.terminal_result.gate != self.gate
            or self.terminal_result.resubmission_permitted
        ):
            raise ValueError("terminal VASP checkpoint binding mismatch")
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


def read_vasp_submission_result(
    *,
    state_store: DurableStateStorePort,
    request: VaspSubmissionLocatorRequest,
    resolved: VaspResolvedSubmission,
) -> VaspSubmissionResult:
    """Read an original recorded submission in the caller's trusted store scope.

    This never submits, replays, repairs or writes. It does not authenticate the
    resolver/store issuer or authorize transport. Source adapters must also bind
    signed evidence and the native runner's original accepted submission.
    """
    request = VaspSubmissionLocatorRequest.model_validate_json(request.model_dump_json())
    resolved = VaspResolvedSubmission.model_validate_json(resolved.model_dump_json())
    if _resolution_blockers(request, resolved):
        raise QualificationBoundaryError("VASP submission source resolution mismatch")
    key = _submission_state_key((resolved.campaign_id, resolved.task_key))
    raw = state_store.read(key)
    if raw is None:
        raise QualificationBoundaryError("VASP original submission checkpoint missing")
    record = DurableStateRecord.model_validate_json(raw.model_dump_json())
    if record.key != key:
        raise QualificationBoundaryError("VASP original submission checkpoint key mismatch")
    checkpoint = _checkpoint_from_record(record)
    result = checkpoint.terminal_result
    if (
        checkpoint.saga.campaign_id != resolved.campaign_id
        or checkpoint.saga.task_key != resolved.task_key
        or checkpoint.request.submission_locator != request.submission_locator
        or checkpoint.request.submission_ref != request.submission_ref
    ):
        raise QualificationBoundaryError("VASP original submission checkpoint binding mismatch")
    if result is None or result.status not in {
        VaspSubmissionStatus.EVIDENCE_RECORDED,
        VaspSubmissionStatus.JOB_START_VERIFIED,
    }:
        raise QualificationBoundaryError("VASP original recorded submission required")
    native = result.runner_result
    if (
        native is None
        or native.run_handle is None
        or native.failure is not None
        or native.request_id != checkpoint.request.request_id + ".runner-submit"
        or native.run_handle.external_id != result.scheduler_job_id
        or native.run_handle.runner_profile_id != resolved.runner_profile_ref
        or native.run_handle.task_id != resolved.input_bundle.task_id
    ):
        raise QualificationBoundaryError("VASP original accepted submission binding mismatch")
    return result.model_copy(deep=True)


class VaspSubmissionService:
    def __init__(
        self,
        *,
        resolver: VaspSubmissionResolverPort,
        staging: VaspSubmissionStagingPort,
        runner: RunnerPort,
        evidence_writer: VaspSubmissionEvidencePort,
        production_isolation_verifier: ProductionIsolationVerifierPort | None = None,
        state_store: DurableStateStorePort | None = None,
        job_start_verifier: JobStartManifestVerifierPort | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._resolver = resolver
        self._staging = staging
        self._runner = runner
        self._evidence_writer = evidence_writer
        self._production_isolation_verifier = production_isolation_verifier
        self._state_store = state_store
        self._job_start_verifier = job_start_verifier
        self._clock = clock or (lambda: datetime.now(UTC))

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
        saga = empty_submission_saga_v3(
            campaign_id=resolved.campaign_id,
            task_key=resolved.task_key,
        )
        dependency_blockers: list[str] = []
        if self._state_store is None:
            dependency_blockers.append("durable_submission_state_required")
        if self._job_start_verifier is None:
            dependency_blockers.append("job_start_verifier_required")
        if dependency_blockers:
            return _submission_result(
                request=checked_request,
                status=VaspSubmissionStatus.BLOCKED,
                saga=saga,
                blockers=dependency_blockers,
            )
        previous_record = self._read_checkpoint_record(submission_key)
        if previous_record is not None:
            return self._replay_checkpoint(
                checked_request=checked_request,
                resolved=resolved,
                record=previous_record,
            )
        staged_inputs = self._stage_submission_inputs(checked_request, resolved, saga)
        if isinstance(staged_inputs, VaspSubmissionResult):
            return staged_inputs
        local_readback, staged, staged_readback, expected_staged_manifest, approval_gate, saga = (
            staged_inputs
        )
        admitted = self._admit_submission(
            checked_request,
            resolved,
            saga,
            local_readback,
            staged,
            staged_readback,
            expected_staged_manifest,
            approval_gate,
        )
        if isinstance(admitted, VaspSubmissionResult):
            return admitted
        saga, gate, runner_request = admitted
        submitted = self._execute_submission(
            checked_request,
            resolved,
            saga,
            expected_staged_manifest,
            gate,
            runner_request,
        )
        if isinstance(submitted, VaspSubmissionResult):
            return submitted
        saga, runner_result, scheduler_job_id = submitted
        return self._record_submission_evidence(
            checked_request,
            resolved,
            saga,
            expected_staged_manifest,
            gate,
            runner_result,
            scheduler_job_id,
        )

    def _stage_submission_inputs(
        self,
        checked_request: VaspSubmissionLocatorRequest,
        resolved: VaspResolvedSubmission,
        saga: SubmissionSagaV3Projection,
    ) -> (
        VaspSubmissionResult
        | tuple[
            TrustedSubmissionReadback,
            VaspStagingResult,
            TrustedSubmissionReadback,
            SubmissionInputManifest,
            GateResult,
            SubmissionSagaV3Projection,
        ]
    ):
        resolution_blockers = _resolution_blockers(checked_request, resolved)
        approval_gate = _validate_resolved_submission_approval(
            resolved,
            evaluated_at=_utc_timestamp(self._clock()),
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
        remote_execution_blockers = _remote_execution_blockers(
            staged=staged,
            resolved=resolved,
            staged_readback=staged_readback,
            job_start_verifier=self._job_start_verifier,
        )
        if remote_execution_blockers:
            saga = self._compensate(
                saga,
                resolved,
                sequence=4,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                failure_reason="remote_execution_blocked:" + ",".join(remote_execution_blockers),
            )
            return _submission_result(
                request=checked_request,
                status=VaspSubmissionStatus.BLOCKED,
                saga=saga,
                blockers=remote_execution_blockers,
            )
        return (
            local_readback,
            staged,
            staged_readback,
            expected_staged_manifest,
            approval_gate,
            saga,
        )

    def _admit_submission(
        self,
        checked_request: VaspSubmissionLocatorRequest,
        resolved: VaspResolvedSubmission,
        saga: SubmissionSagaV3Projection,
        local_readback: TrustedSubmissionReadback,
        staged: VaspStagingResult,
        staged_readback: TrustedSubmissionReadback,
        expected_staged_manifest: SubmissionInputManifest,
        approval_gate: GateResult,
    ) -> (
        VaspSubmissionResult
        | tuple[SubmissionSagaV3Projection, SubmissionGateV3, RunnerSubmitRequest]
    ):
        submission_key = (resolved.campaign_id, resolved.task_key)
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
                submission_approval=_submission_approval_projection(
                    resolved,
                    approval_gate=approval_gate,
                ),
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
        saga = self._advance(
            saga,
            resolved,
            step=SubmissionSagaV3Step.SUBMIT_INTENT,
            sequence=5,
            staged_manifest_sha256=expected_staged_manifest.content_sha256,
            payload=staged.remote_execution_binding,
        )
        intent_checkpoint = VaspSubmissionCheckpoint(
            request=checked_request,
            saga=saga,
            gate=gate,
        )
        intent_receipt = self._write_checkpoint(
            submission_key,
            checkpoint=intent_checkpoint,
            expected_revision=0,
        )
        if intent_receipt.status is not DurableStateWriteStatus.CREATED:
            current_record = self._read_checkpoint_record(submission_key)
            if current_record is None:
                raise QualificationBoundaryError(
                    "VASP durable submit intent was not created and cannot be read"
                )
            return self._replay_checkpoint(
                checked_request=checked_request,
                resolved=resolved,
                record=current_record,
            )
        runner_request = _runner_request(
            checked_request,
            resolved,
            staged,
            admitted_at=gate.admitted_at,
        )
        return saga, gate, runner_request

    def _execute_submission(
        self,
        checked_request: VaspSubmissionLocatorRequest,
        resolved: VaspResolvedSubmission,
        saga: SubmissionSagaV3Projection,
        expected_staged_manifest: SubmissionInputManifest,
        gate: SubmissionGateV3,
        runner_request: RunnerSubmitRequest,
    ) -> VaspSubmissionResult | tuple[SubmissionSagaV3Projection, RunnerSubmitResult, str]:
        submission_key = (resolved.campaign_id, resolved.task_key)
        try:
            raw_runner_result = self._runner.submit(runner_request)
        except Exception as exc:
            failure_reason = f"runner_submit_failed:{type(exc).__name__}"
            saga = self._advance(
                saga,
                resolved,
                step=SubmissionSagaV3Step.SUBMIT_RESULT_UNKNOWN,
                sequence=6,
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
                    sequence=6,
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
                sequence=6,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                payload=raw_payload,
                scheduler_job_id=scheduler_job_id,
            )
            saga = self._advance(
                saga,
                resolved,
                step=SubmissionSagaV3Step.BIND_JOB,
                sequence=7,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                payload=raw_payload,
                scheduler_job_id=scheduler_job_id,
            )
            saga = self._compensate(
                saga,
                resolved,
                sequence=8,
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
                sequence=6,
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
        if (
            runner_result.run_handle.task_id != runner_request.input_bundle.task_id
            or runner_result.run_handle.runner_profile_id != resolved.runner_profile_ref
            or runner_result.run_handle.remote_execution_binding
            != runner_request.remote_execution_binding
        ):
            failure_reason = "runner_submit_handle_binding_mismatch"
            saga = self._advance(
                saga,
                resolved,
                step=SubmissionSagaV3Step.SUBMIT,
                sequence=6,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                payload=runner_result,
                scheduler_job_id=scheduler_job_id,
            )
            saga = self._advance(
                saga,
                resolved,
                step=SubmissionSagaV3Step.BIND_JOB,
                sequence=7,
                staged_manifest_sha256=expected_staged_manifest.content_sha256,
                payload=runner_result,
                scheduler_job_id=scheduler_job_id,
            )
            saga = self._compensate(
                saga,
                resolved,
                sequence=8,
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
        saga = self._advance(
            saga,
            resolved,
            step=SubmissionSagaV3Step.SUBMIT,
            sequence=6,
            staged_manifest_sha256=expected_staged_manifest.content_sha256,
            payload=runner_result,
            scheduler_job_id=scheduler_job_id,
        )
        saga = self._advance(
            saga,
            resolved,
            step=SubmissionSagaV3Step.BIND_JOB,
            sequence=7,
            staged_manifest_sha256=expected_staged_manifest.content_sha256,
            payload=runner_result,
            scheduler_job_id=scheduler_job_id,
        )
        return saga, runner_result, scheduler_job_id

    def _record_submission_evidence(
        self,
        checked_request: VaspSubmissionLocatorRequest,
        resolved: VaspResolvedSubmission,
        saga: SubmissionSagaV3Projection,
        expected_staged_manifest: SubmissionInputManifest,
        gate: SubmissionGateV3,
        runner_result: RunnerSubmitResult,
        scheduler_job_id: str,
    ) -> VaspSubmissionResult:
        submission_key = (resolved.campaign_id, resolved.task_key)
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
                sequence=8,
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
                sequence=8,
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

    def verify_job_start(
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
        record = self._read_checkpoint_record(submission_key)
        if record is None:
            return _submission_result(
                request=checked_request,
                status=VaspSubmissionStatus.BLOCKED,
                saga=empty_submission_saga_v3(
                    campaign_id=resolved.campaign_id,
                    task_key=resolved.task_key,
                ),
                blockers=["durable_submission_checkpoint_missing"],
            )
        checkpoint = _checkpoint_from_record(record)
        terminal = checkpoint.terminal_result
        if terminal is None:
            return self._replay_checkpoint(
                checked_request=checked_request,
                resolved=resolved,
                record=record,
            )
        if terminal.status is not VaspSubmissionStatus.EVIDENCE_RECORDED:
            return terminal
        verifier = self._job_start_verifier
        runner_result = terminal.runner_result
        run_handle = None if runner_result is None else runner_result.run_handle
        binding = None if run_handle is None else run_handle.remote_execution_binding
        if verifier is None or run_handle is None or binding is None:
            failure_reason = "job_start_verification_dependency_missing"
            saga = self._compensate(
                terminal.saga,
                resolved,
                sequence=len(terminal.saga.applied_idempotency_keys) + 1,
                staged_manifest_sha256=terminal.saga.staged_manifest_sha256 or "",
                failure_reason=failure_reason,
            )
            return self._remember_terminal_result(
                submission_key,
                _submission_result(
                    request=terminal.request,
                    status=VaspSubmissionStatus.FAILED_AFTER_SUBMIT,
                    saga=saga,
                    gate=terminal.gate,
                    runner_result=runner_result,
                    evidence_ref=terminal.evidence_ref,
                    scheduler_job_id=terminal.scheduler_job_id,
                    failure_reason=failure_reason,
                ),
            )
        verification_request = JobStartManifestVerificationRequestV1(
            request_id=f"{checked_request.request_id}.job-start-verification",
            run_handle=run_handle,
            expected_binding=binding,
            requested_at=_utc_timestamp(self._clock()),
        )
        try:
            raw_verification = verifier.verify(verification_request)
            verification = JobStartManifestVerificationV1.model_validate(
                raw_verification.model_dump(mode="python")
            )
            if verification.request != verification_request:
                raise QualificationBoundaryError(
                    "job-start verifier returned a result for another request"
                )
        except Exception as exc:
            failure_reason = f"job_start_verification_failed:{type(exc).__name__}"
            saga = self._compensate(
                terminal.saga,
                resolved,
                sequence=len(terminal.saga.applied_idempotency_keys) + 1,
                staged_manifest_sha256=terminal.saga.staged_manifest_sha256 or "",
                failure_reason=failure_reason,
            )
            return self._remember_terminal_result(
                submission_key,
                _submission_result(
                    request=terminal.request,
                    status=VaspSubmissionStatus.FAILED_AFTER_SUBMIT,
                    saga=saga,
                    gate=terminal.gate,
                    runner_result=runner_result,
                    evidence_ref=terminal.evidence_ref,
                    scheduler_job_id=terminal.scheduler_job_id,
                    failure_reason=failure_reason,
                ),
            )
        if verification.status is JobStartManifestVerificationStatus.VERIFIED:
            saga = self._advance(
                terminal.saga,
                resolved,
                step=SubmissionSagaV3Step.JOB_START_VERIFY,
                sequence=len(terminal.saga.applied_idempotency_keys) + 1,
                staged_manifest_sha256=terminal.saga.staged_manifest_sha256 or "",
                payload=verification,
                scheduler_job_id=terminal.scheduler_job_id,
                evidence_ref=terminal.evidence_ref,
            )
            updated = _submission_result(
                request=terminal.request,
                status=VaspSubmissionStatus.JOB_START_VERIFIED,
                saga=saga,
                gate=terminal.gate,
                runner_result=runner_result,
                evidence_ref=terminal.evidence_ref,
                scheduler_job_id=terminal.scheduler_job_id,
                job_start_verification=verification,
            )
        else:
            failure_reason = "job_start_manifest_verification_rejected"
            saga = self._compensate(
                terminal.saga,
                resolved,
                sequence=len(terminal.saga.applied_idempotency_keys) + 1,
                staged_manifest_sha256=terminal.saga.staged_manifest_sha256 or "",
                failure_reason=failure_reason,
            )
            updated = _submission_result(
                request=terminal.request,
                status=VaspSubmissionStatus.FAILED_AFTER_SUBMIT,
                saga=saga,
                gate=terminal.gate,
                runner_result=runner_result,
                evidence_ref=terminal.evidence_ref,
                scheduler_job_id=terminal.scheduler_job_id,
                failure_reason=failure_reason,
                job_start_verification=verification,
            )
        return self._remember_terminal_result(submission_key, updated)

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
                "VASP durable authority cannot store a retryable terminal result"
            )
        if result.gate is None:
            raise QualificationBoundaryError("VASP terminal result requires its admitted gate")
        current_record = self._read_checkpoint_record(submission_key)
        if current_record is None:
            raise QualificationBoundaryError("VASP submit intent is missing from durable state")
        checkpoint = VaspSubmissionCheckpoint(
            request=result.request,
            saga=result.saga,
            gate=result.gate,
            terminal_result=result,
        )
        receipt = self._write_checkpoint(
            submission_key,
            checkpoint=checkpoint,
            expected_revision=current_record.revision,
        )
        if receipt.status in {
            DurableStateWriteStatus.UPDATED,
            DurableStateWriteStatus.IDEMPOTENT_REPLAY,
        }:
            if receipt.record is None:
                raise QualificationBoundaryError(
                    "VASP durable terminal receipt omitted its state record"
                )
            return _checkpoint_from_record(receipt.record).terminal_result or result
        authoritative_record = self._read_checkpoint_record(submission_key)
        if authoritative_record is not None:
            authoritative = _checkpoint_from_record(authoritative_record).terminal_result
            if authoritative is not None:
                return authoritative
        raise QualificationBoundaryError("VASP durable terminal result write conflicted")

    def _read_checkpoint_record(
        self,
        submission_key: tuple[str, str],
    ) -> DurableStateRecord | None:
        if self._state_store is None:
            raise QualificationBoundaryError("VASP durable state store is unavailable")
        try:
            record = self._state_store.read(_submission_state_key(submission_key))
        except Exception as exc:
            raise QualificationBoundaryError("VASP durable state read failed") from exc
        if record is not None:
            _checkpoint_from_record(record)
        return record

    def _write_checkpoint(
        self,
        submission_key: tuple[str, str],
        *,
        checkpoint: VaspSubmissionCheckpoint,
        expected_revision: int,
    ) -> DurableStateWriteReceipt:
        if self._state_store is None:
            raise QualificationBoundaryError("VASP durable state store is unavailable")
        try:
            return self._state_store.compare_and_set(
                DurableStateWriteRequest(
                    key=_submission_state_key(submission_key),
                    schema_ref=VASP_SUBMISSION_CHECKPOINT_CONTRACT_VERSION,
                    expected_revision=expected_revision,
                    payload=checkpoint.model_dump(mode="json"),
                    recorded_at=_utc_timestamp(self._clock()),
                )
            )
        except Exception as exc:
            raise QualificationBoundaryError("VASP durable state write failed") from exc

    def _replay_checkpoint(
        self,
        *,
        checked_request: VaspSubmissionLocatorRequest,
        resolved: VaspResolvedSubmission,
        record: DurableStateRecord,
    ) -> VaspSubmissionResult:
        checkpoint = _checkpoint_from_record(record)
        if (
            checkpoint.request.submission_locator != checked_request.submission_locator
            or checkpoint.request.submission_ref != checked_request.submission_ref
        ):
            raise QualificationBoundaryError("VASP durable checkpoint request mismatch")
        if checkpoint.terminal_result is not None:
            return checkpoint.terminal_result
        if checkpoint.saga.state is not SubmissionSagaV3State.SUBMITTING:
            raise QualificationBoundaryError("VASP durable checkpoint state is not replayable")
        failure_reason = "durable_submit_intent_recovered_without_result"
        saga = self._advance(
            checkpoint.saga,
            resolved,
            step=SubmissionSagaV3Step.SUBMIT_RESULT_UNKNOWN,
            sequence=len(checkpoint.saga.applied_idempotency_keys) + 1,
            staged_manifest_sha256=(checkpoint.saga.staged_manifest_sha256 or ""),
            payload=failure_reason,
            failure_reason=failure_reason,
        )
        return self._remember_terminal_result(
            (resolved.campaign_id, resolved.task_key),
            _submission_result(
                request=checkpoint.request,
                status=VaspSubmissionStatus.SUBMISSION_RESULT_UNKNOWN,
                saga=saga,
                blockers=["submission_result_unknown"],
                gate=checkpoint.gate,
                failure_reason=failure_reason,
            ),
        )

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


def _validate_resolved_submission_approval(
    resolved: VaspResolvedSubmission,
    *,
    evaluated_at: datetime,
) -> GateResult:
    if resolved.task_family == "neb":
        return evaluate_vasp_neb_execution_input_approval(
            resolved.expected_local_manifest,
            resolved.neb_input_approval,
            evaluated_at=evaluated_at,
        )
    return validate_vasp_submission_approval_v2(
        resolved.expected_local_manifest,
        resolved.final_input_approval,
    )


def _submission_approval_projection(
    resolved: VaspResolvedSubmission,
    *,
    approval_gate: GateResult,
) -> SubmissionApprovalBindingV1 | None:
    approval = resolved.neb_input_approval
    if resolved.task_family != "neb" or approval is None:
        return None
    evidence_refs = (
        approval.ref(),
        DomainRef(
            ref_id=approval.input_evidence.evidence_id,
            ref_type="vasp_neb_input_qualification_evidence",
        ),
        DomainRef(
            ref_id=approval.structure_review.binding_id,
            ref_type="vasp_neb_structure_review_binding",
        ),
        approval.potcar_policy_ref,
    )
    return SubmissionApprovalBindingV1(
        approval_ref=approval.ref(),
        approved=approval_gate.status is GateStatus.PASS and approval.can_submit,
        expected_input_hashes=tuple(
            item for item in resolved.expected_local_manifest.files if item.label != "submit.sh"
        ),
        structure_sha256=resolved.expected_local_manifest.structure_sha256,
        evidence_refs=evidence_refs,
    )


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


def _remote_execution_blockers(
    *,
    staged: VaspStagingResult,
    resolved: VaspResolvedSubmission,
    staged_readback: TrustedSubmissionReadback,
    job_start_verifier: JobStartManifestVerifierPort | None,
) -> list[str]:
    binding = staged.remote_execution_binding
    if binding is None:
        return ["remote_execution_binding_required"]
    blockers: list[str] = []
    if binding.staged_manifest_sha256 != staged.manifest.content_sha256:
        blockers.append("remote_execution_manifest_mismatch")
    if binding.namespace != staged.manifest.namespace:
        blockers.append("remote_execution_namespace_mismatch")
    if binding.staged_ref != staged.staged_ref:
        blockers.append("remote_execution_staged_ref_mismatch")
    if binding.staged_readback_receipt_id != staged_readback.receipt_id:
        blockers.append("remote_execution_readback_mismatch")
    if binding.authorization_ref != resolved.authorization.authorization_id:
        blockers.append("remote_execution_authorization_mismatch")
    if binding.runner_profile_ref != resolved.runner_profile_ref:
        blockers.append("remote_execution_runner_profile_mismatch")
    verifier_ref = getattr(job_start_verifier, "verifier_ref", None)
    if verifier_ref != binding.job_start_verifier_ref:
        blockers.append("job_start_verifier_binding_mismatch")
    return blockers


def _submission_state_key(submission_key: tuple[str, str]) -> DurableStateKey:
    campaign_id, task_key = submission_key
    entity_id = sha256(f"{campaign_id}\0{task_key}".encode()).hexdigest()
    return DurableStateKey(scope="vasp_submission", entity_id=entity_id)


def _checkpoint_from_record(record: DurableStateRecord) -> VaspSubmissionCheckpoint:
    if record.schema_ref != VASP_SUBMISSION_CHECKPOINT_CONTRACT_VERSION:
        raise QualificationBoundaryError("VASP durable checkpoint schema mismatch")
    try:
        return VaspSubmissionCheckpoint.model_validate(record.payload)
    except Exception as exc:
        raise QualificationBoundaryError("VASP durable checkpoint integrity failure") from exc


def _manifest_file_hashes(manifest: SubmissionInputManifest) -> dict[str, str]:
    return {binding.label: binding.sha256 for binding in manifest.files}


def _coerce_staging_result(value: Any) -> VaspStagingResult:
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
            remote_execution_binding=getattr(value, "remote_execution_binding", None),
        )
    except (AttributeError, TypeError, ValueError) as exc:
        raise QualificationBoundaryError("invalid VASP staging result") from exc


def _unvalidated_runner_job_id(value: Any) -> str | None:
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


def _unvalidated_runner_payload(value: Any) -> object:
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
    if staged.remote_execution_binding is None:
        raise QualificationBoundaryError("VASP runner request requires remote execution binding")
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
        remote_execution_binding=staged.remote_execution_binding,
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
    job_start_verification: JobStartManifestVerificationV1 | None = None,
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
        job_start_verification=job_start_verification,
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


def build_production_vasp_submission_service(
    *,
    resolver: VaspSubmissionResolverPort,
    staging: VaspSubmissionStagingPort,
    runner: RunnerPort,
    evidence_writer: VaspSubmissionEvidencePort,
    production_isolation_verifier: ProductionIsolationVerifierPort,
    state_store: DurableStateStorePort,
    job_start_verifier: JobStartManifestVerifierPort,
    clock: Callable[[], datetime] | None = None,
) -> VaspSubmissionService:
    if not isinstance(state_store, DurableStateStorePort):
        raise TypeError("production VASP submission requires a durable state store")
    if not isinstance(job_start_verifier, JobStartManifestVerifierPort):
        raise TypeError("production VASP submission requires a job-start verifier")
    return VaspSubmissionService(
        resolver=resolver,
        staging=staging,
        runner=runner,
        evidence_writer=evidence_writer,
        production_isolation_verifier=production_isolation_verifier,
        state_store=state_store,
        job_start_verifier=job_start_verifier,
        clock=clock,
    )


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
    "build_production_vasp_submission_service",
    "read_vasp_submission_result",
]
