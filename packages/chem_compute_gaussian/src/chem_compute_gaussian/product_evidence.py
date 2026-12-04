"""Gaussian product-level thermochemistry evidence package assembly.

This module provides the versioned public contract for building, validating, and
persisting Gaussian thermochemistry result evidence packages that bind:
- Checkpoint processing receipts
- Frequency analysis data
- Thermochemistry extraction
- Reference state and method profile
- Parser output and quality gates
- Authorization receipts
- Durable artifact evidence
- Provenance graph assembly

The product evidence package derives, rather than accepts, the qualification
ceiling from available parser, checkpoint, frequency, and thermochemistry evidence.
Missing evidence blocks qualification, not execution.

Contract version: gaussian.product_evidence.v1
"""

from __future__ import annotations

from enum import StrEnum
from hashlib import sha256

from chem_compute_core.artifact_provenance import (
    EvidencePackageAssemblyModel,
    EvidencePackageAssemblyRequest,
    assemble_evidence_package,
)
from chem_compute_core.contracts import (
    ArtifactRole,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    GateResult,
    GateStatus,
    MethodProfileRef,
    ParsedResult,
    ReferenceState,
    ResultPackage,
    RunHandle,
    RunnerArtifactCollectionResult,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitResult,
)
from chem_compute_core.object_store import (
    ObjectStoreReadReceipt,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteStatus,
)
from chem_compute_core.provenance_store import (
    ProvenanceGraph,
    ProvenanceGraphEdge,
    ProvenanceGraphNode,
    ProvenanceNodeRole,
    ProvenanceRelation,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class QualificationBoundaryError(ValueError):
    """Raised when an intake result would exceed its local preview boundary."""


__all__ = [
    "GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION",
    "GaussianDurableArtifactEvidence",
    "GaussianEvidenceArtifactKind",
    "GaussianProductEvidencePackage",
    "GaussianProductEvidenceRequest",
    "assemble_gaussian_product_evidence",
]

GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION = "gaussian.product_evidence.v1"

_AUTHORIZED_REAL_LEVELS = frozenset(
    {
        EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        EvidenceLevel.REPRODUCED_REAL_COMPUTE,
    }
)

_AUTHORIZATION_RECEIPT_PREFIX = "authorization.receipt.v1."


class GaussianEvidenceArtifactKind(StrEnum):
    """Artifact kinds tracked in Gaussian product evidence."""

    INPUT_FILE = "input_file"
    CHECKPOINT_FILE = "checkpoint_file"
    LOG_FILE = "log_file"
    FORMATTED_CHECKPOINT = "formatted_checkpoint"
    FREQUENCY_OUTPUT = "frequency_output"
    THERMOCHEMISTRY_OUTPUT = "thermochemistry_output"
    RUNNER_STDOUT = "runner_stdout"
    RUNNER_STDERR = "runner_stderr"
    AUTHORIZATION_RECEIPT = "authorization_receipt"


_INPUT_KINDS = frozenset({GaussianEvidenceArtifactKind.INPUT_FILE})
_RAW_OUTPUT_KINDS = frozenset(
    {
        GaussianEvidenceArtifactKind.LOG_FILE,
        GaussianEvidenceArtifactKind.CHECKPOINT_FILE,
    }
)
_LOG_KINDS = frozenset(
    {
        GaussianEvidenceArtifactKind.RUNNER_STDOUT,
        GaussianEvidenceArtifactKind.RUNNER_STDERR,
    }
)
_REQUIRED_ARTIFACT_KINDS = _INPUT_KINDS | _RAW_OUTPUT_KINDS | _LOG_KINDS

_EXPECTED_ARTIFACT_ROLES: dict[GaussianEvidenceArtifactKind, ArtifactRole] = {
    GaussianEvidenceArtifactKind.INPUT_FILE: ArtifactRole.INPUT,
    GaussianEvidenceArtifactKind.CHECKPOINT_FILE: ArtifactRole.RAW_OUTPUT,
    GaussianEvidenceArtifactKind.LOG_FILE: ArtifactRole.RAW_OUTPUT,
    GaussianEvidenceArtifactKind.FORMATTED_CHECKPOINT: ArtifactRole.RAW_OUTPUT,
    GaussianEvidenceArtifactKind.FREQUENCY_OUTPUT: ArtifactRole.RAW_OUTPUT,
    GaussianEvidenceArtifactKind.THERMOCHEMISTRY_OUTPUT: ArtifactRole.RAW_OUTPUT,
    GaussianEvidenceArtifactKind.RUNNER_STDOUT: ArtifactRole.LOG,
    GaussianEvidenceArtifactKind.RUNNER_STDERR: ArtifactRole.LOG,
    GaussianEvidenceArtifactKind.AUTHORIZATION_RECEIPT: ArtifactRole.EVIDENCE_PACKET,
}


class GaussianDurableArtifactEvidence(BaseModel):
    """One Gaussian artifact whose shared-store write and readback agree exactly."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: GaussianEvidenceArtifactKind
    write_receipt: ObjectStoreWriteReceipt
    read_receipt: ObjectStoreReadReceipt

    @field_validator("write_receipt")
    @classmethod
    def _validate_write_receipt(cls, v: ObjectStoreWriteReceipt) -> ObjectStoreWriteReceipt:
        if v.status != ObjectStoreWriteStatus.STORED:
            msg = f"Write receipt status must be STORED, got {v.status}"
            raise ValueError(msg)
        return v

    @field_validator("read_receipt")
    @classmethod
    def _validate_read_receipt(cls, v: ObjectStoreReadReceipt) -> ObjectStoreReadReceipt:
        if not v.integrity_verified:
            msg = "Read receipt must have integrity_verified=True"
            raise ValueError(msg)
        return v

    @model_validator(mode="after")
    def _validate_receipts_agree(self) -> GaussianDurableArtifactEvidence:
        write = self.write_receipt
        read = self.read_receipt
        artifact = write.artifact_receipt
        if artifact is None:
            raise ValueError("Durable artifact evidence requires an artifact receipt")
        if write.status != ObjectStoreWriteStatus.STORED:
            raise ValueError("Durable artifact evidence requires a stored write receipt")
        if write.manifest_sha256 is None:
            raise ValueError("Durable artifact evidence requires a manifest hash")
        if not read.integrity_verified:
            raise ValueError("Durable artifact evidence requires verified readback")
        if write.content_sha256 != read.content_sha256:
            msg = (
                f"Write and read content hashes disagree: "
                f"{write.content_sha256} != {read.content_sha256}"
            )
            raise ValueError(msg)
        if write.manifest_sha256 != read.manifest_sha256:
            msg = (
                f"Write and read manifest hashes disagree: "
                f"{write.manifest_sha256} != {read.manifest_sha256}"
            )
            raise ValueError(msg)
        for field in (
            "object_uri",
            "manifest_uri",
            "profile_id",
            "namespace_id",
            "object_key",
            "content_sha256",
            "manifest_sha256",
            "producer_ref",
            "authorization_receipt_ref",
        ):
            if getattr(write, field) != getattr(read, field):
                raise ValueError(f"Write and read {field} values disagree")
        if artifact != read.artifact_receipt:
            raise ValueError("Write and read artifact receipts disagree")
        if write.byte_size != artifact.byte_size:
            raise ValueError("Artifact receipt byte size does not match store receipts")
        if len(read.content) != artifact.byte_size:
            raise ValueError("Read content byte size does not match artifact receipt")
        if artifact.media_type != read.media_type:
            raise ValueError("Artifact receipt media type does not match read receipt")
        if artifact.producer_ref != read.producer_ref:
            raise ValueError("Artifact receipt producer does not match read receipt")
        if artifact.sha256.lower() != write.content_sha256.lower():
            raise ValueError("Artifact receipt content hash does not match store receipt")
        if artifact.artifact_id != f"artifact.sha256.{write.content_sha256.lower()}":
            raise ValueError("Artifact receipt ID is not bound to its content hash")
        if artifact.producing_run_id != read.producing_run_id:
            raise ValueError("Artifact receipt producing run does not match read receipt")
        if sha256(read.content).hexdigest() != write.content_sha256:
            raise ValueError("Read content does not match its content hash")
        try:
            expected_role = _EXPECTED_ARTIFACT_ROLES[self.kind]
            artifact_role = ArtifactRole(artifact.role)
            read_role = ArtifactRole(read.role)
        except (KeyError, ValueError) as exc:
            raise ValueError("Unsupported Gaussian artifact role") from exc
        if artifact_role != expected_role or read_role != expected_role:
            raise ValueError(
                f"Gaussian {self.kind.value} artifact must use {expected_role.value} role"
            )
        return self

    def artifact_ref(self) -> DomainRef:
        """Return a DomainRef for this artifact suitable for provenance graph construction."""
        artifact = self.write_receipt.artifact_receipt
        if artifact is None:  # pragma: no cover - guarded by model validation
            raise QualificationBoundaryError("durable artifact receipt is missing")
        return DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")


class GaussianProductEvidenceRequest(BaseModel):
    """Evidence inputs for one Gaussian thermochemistry result qualification assessment."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION
    evidence_package_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    checkpoint_receipt_ref: DomainRef | None = None
    run_handle: RunHandle
    submit_result: RunnerSubmitResult
    terminal_status: RunnerQueueStatus
    collection_result: RunnerArtifactCollectionResult
    artifact_evidence: tuple[GaussianDurableArtifactEvidence, ...] = ()
    parsed_result_ref: DomainRef | None = None
    parsed_result: ParsedResult | None = None
    parser_version: str | None = None
    parser_quality_gate: GateResult | None = None
    parser_evidence_level: EvidenceLevel = EvidenceLevel.PARSER_REPLAY
    method_profile_ref: MethodProfileRef | None = None
    reference_state: ReferenceState | None = None
    thermochemistry_gate: GateResult | None = None
    frequency_gate: GateResult | None = None
    analysis_result_ref: DomainRef | None = None
    evidence_level: EvidenceLevel = EvidenceLevel.REMOTE_RECEIPT
    citation_refs: tuple[DomainRef, ...] = Field(min_length=1)
    limitations: tuple[str, ...] = Field(min_length=1)

    @field_validator("run_handle")
    @classmethod
    def revalidate_run_handle(cls, value: RunHandle) -> RunHandle:
        return RunHandle.model_validate(value.model_dump(mode="python"))

    @field_validator("submit_result")
    @classmethod
    def revalidate_submit_result(
        cls,
        value: RunnerSubmitResult,
    ) -> RunnerSubmitResult:
        return RunnerSubmitResult.model_validate(value.model_dump(mode="python"))

    @field_validator("terminal_status")
    @classmethod
    def revalidate_terminal_status(
        cls,
        value: RunnerQueueStatus,
    ) -> RunnerQueueStatus:
        return RunnerQueueStatus.model_validate(value.model_dump(mode="python"))

    @field_validator("collection_result")
    @classmethod
    def revalidate_collection_result(
        cls,
        value: RunnerArtifactCollectionResult,
    ) -> RunnerArtifactCollectionResult:
        return RunnerArtifactCollectionResult.model_validate(value.model_dump(mode="python"))

    @field_validator("artifact_evidence")
    @classmethod
    def revalidate_artifact_evidence(
        cls,
        values: tuple[GaussianDurableArtifactEvidence, ...],
    ) -> tuple[GaussianDurableArtifactEvidence, ...]:
        return tuple(
            GaussianDurableArtifactEvidence.model_validate(value.model_dump(mode="python"))
            for value in values
        )

    @field_validator("parsed_result")
    @classmethod
    def revalidate_parsed_result(
        cls,
        value: ParsedResult | None,
    ) -> ParsedResult | None:
        if value is None:
            return None
        return ParsedResult.model_validate(value.model_dump(mode="python"))

    @field_validator("parser_quality_gate", "thermochemistry_gate", "frequency_gate")
    @classmethod
    def revalidate_optional_gate(
        cls,
        value: GateResult | None,
    ) -> GateResult | None:
        if value is None:
            return None
        return GateResult.model_validate(value.model_dump(mode="python"))

    @field_validator("reference_state")
    @classmethod
    def revalidate_reference_state(
        cls,
        value: ReferenceState | None,
    ) -> ReferenceState | None:
        if value is None:
            return None
        return ReferenceState.model_validate(value.model_dump(mode="python"))

    @model_validator(mode="after")
    def validate_contract_version(self) -> GaussianProductEvidenceRequest:
        if self.contract_version != GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION:
            msg = (
                f"contract_version mismatch: got {self.contract_version}, "
                f"expected {GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION}"
            )
            raise ValueError(msg)
        return self


class GaussianProductEvidencePackage(BaseModel):
    """Result from one Gaussian thermochemistry product-evidence assessment."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION
    request: GaussianProductEvidenceRequest
    result_package: ResultPackage | None
    provenance_graph: ProvenanceGraph | None
    claim_eligibility_ceiling: ClaimEligibility
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]

    @model_validator(mode="after")
    def validate_contract_version_match(self) -> GaussianProductEvidencePackage:
        if self.contract_version != self.request.contract_version:
            msg = "package and request contract_version must match"
            raise ValueError(msg)
        return self


def _add_blocker(blockers: list[str], blocker: str) -> None:
    """Append one blocker once, keeping the returned contract deterministic."""
    if blocker not in blockers:
        blockers.append(blocker)


def _validate_runtime_artifact(
    artifact: GaussianDurableArtifactEvidence,
    *,
    run_id: str,
    blockers: list[str],
) -> None:
    """Validate receipt fields that may be changed by an untrusted model copy.

    Pydantic validates an artifact when it is first constructed, but callers can
    still create a shallow ``model_copy(update=...)`` with a tampered nested
    receipt. Product assembly must therefore re-check the complete round trip
    before it derives any evidence or provenance references.
    """
    kind = artifact.kind.value
    write = artifact.write_receipt
    read = artifact.read_receipt
    stored = write.artifact_receipt

    if write.status != ObjectStoreWriteStatus.STORED:
        _add_blocker(blockers, f"artifact_write_not_stored:{kind}")
    if write.manifest_sha256 is None:
        _add_blocker(blockers, f"artifact_manifest_missing:{kind}")
    if not read.integrity_verified:
        _add_blocker(blockers, f"artifact_readback_not_verified_{kind}")
    if stored is None:
        _add_blocker(blockers, f"artifact_receipt_missing:{kind}")
        return

    if stored != read.artifact_receipt:
        _add_blocker(blockers, f"artifact_receipt_readback_mismatch:{kind}")
    for field in (
        "object_uri",
        "manifest_uri",
        "profile_id",
        "namespace_id",
        "object_key",
        "content_sha256",
        "manifest_sha256",
        "producer_ref",
        "authorization_receipt_ref",
    ):
        if getattr(write, field) != getattr(read, field):
            _add_blocker(blockers, f"artifact_{field}_mismatch:{kind}")
    if write.byte_size != stored.byte_size:
        _add_blocker(blockers, f"artifact_byte_size_mismatch:{kind}")
    if len(read.content) != stored.byte_size:
        _add_blocker(blockers, f"artifact_content_size_mismatch:{kind}")
    if stored.media_type != read.media_type:
        _add_blocker(blockers, f"artifact_media_type_mismatch:{kind}")
    if stored.producer_ref != read.producer_ref:
        _add_blocker(blockers, f"artifact_producer_mismatch:{kind}")
    if stored.sha256.lower() != write.content_sha256.lower():
        _add_blocker(blockers, f"artifact_receipt_hash_mismatch:{kind}")
    if stored.artifact_id != f"artifact.sha256.{write.content_sha256.lower()}":
        _add_blocker(blockers, f"artifact_receipt_id_mismatch:{kind}")
    if stored.producing_run_id != read.producing_run_id:
        _add_blocker(blockers, f"artifact_producing_run_readback_mismatch:{kind}")
    if sha256(read.content).hexdigest() != write.content_sha256:
        _add_blocker(blockers, f"artifact_content_hash_mismatch:{kind}")

    expected_role = _EXPECTED_ARTIFACT_ROLES.get(artifact.kind)
    try:
        actual_write_role = ArtifactRole(stored.role)
        actual_read_role = ArtifactRole(read.role)
    except ValueError:
        _add_blocker(blockers, f"artifact_role_invalid:{kind}")
    else:
        if expected_role is not None and (
            actual_write_role != expected_role or actual_read_role != expected_role
        ):
            _add_blocker(blockers, f"artifact_role_mismatch:{kind}")

    if artifact.kind in _RAW_OUTPUT_KINDS | _LOG_KINDS:
        if stored.producing_run_id is None:
            _add_blocker(blockers, f"artifact_producing_run_missing:{kind}")
        elif stored.producing_run_id != run_id:
            _add_blocker(blockers, f"artifact_producing_run_mismatch:{kind}")
        if read.producing_run_id != run_id:
            _add_blocker(blockers, f"artifact_read_producing_run_mismatch:{kind}")


def assemble_gaussian_product_evidence(
    request: GaussianProductEvidenceRequest,
) -> GaussianProductEvidencePackage:
    """Build a Gaussian product evidence package from validated input evidence.

    This function derives the qualification ceiling from available evidence and
    fails closed when evidence is missing or inconsistent.
    """
    blockers: list[str] = []
    warnings: list[str] = []

    run_id = request.run_handle.run_id
    _check_runner_chain(request, run_id=run_id, blockers=blockers)

    artifact_by_kind = _check_artifact_chain(request, run_id=run_id, blockers=blockers)

    _check_parser_science_chain(request, artifact_by_kind=artifact_by_kind, blockers=blockers)

    submit_authorization_ref = _check_authorization_chain(
        request, artifact_by_kind=artifact_by_kind, blockers=blockers)

    # Validate evidence level
    if request.evidence_level not in _AUTHORIZED_REAL_LEVELS:
        _add_blocker(
            blockers,
            f"evidence_level_must_be_authorized_real_got_{request.evidence_level.value}",
        )

    # Derive claim eligibility ceiling
    if blockers:
        claim_eligibility_ceiling = ClaimEligibility.ENGINEERING_VALIDATION
    elif request.parser_evidence_level == EvidenceLevel.PARSER_REPLAY:
        claim_eligibility_ceiling = ClaimEligibility.ENGINEERING_VALIDATION
        warnings.append("parser_evidence_is_replay_only")
    else:
        claim_eligibility_ceiling = ClaimEligibility.INTERNAL_REVIEW

    # Collect artifact refs for assembly
    input_artifact_refs = [
        DomainRef(
            ref_type="stored",
            ref_id=art.read_receipt.artifact_receipt.artifact_id,
        )
        for art in artifact_by_kind.values()
        if art.kind in _INPUT_KINDS
        and art.read_receipt.artifact_receipt is not None
    ]
    output_artifact_refs = [
        DomainRef(
            ref_type="stored",
            ref_id=art.read_receipt.artifact_receipt.artifact_id,
        )
        for art in artifact_by_kind.values()
        if art.kind in _RAW_OUTPUT_KINDS
        and art.read_receipt.artifact_receipt is not None
    ]

    # Collect gate refs and statuses
    gate_refs: list[DomainRef] = []
    gate_statuses: list[GateStatus] = []
    if request.parser_quality_gate:
        gate_refs.append(
            DomainRef(ref_id=request.parser_quality_gate.gate_id, ref_type="gate_result")
        )
        gate_statuses.append(request.parser_quality_gate.status)
    if request.thermochemistry_gate:
        gate_refs.append(
            DomainRef(ref_id=request.thermochemistry_gate.gate_id, ref_type="gate_result")
        )
        gate_statuses.append(request.thermochemistry_gate.status)
    if request.frequency_gate:
        gate_refs.append(DomainRef(ref_id=request.frequency_gate.gate_id, ref_type="gate_result"))
        gate_statuses.append(request.frequency_gate.status)

    # Build evidence assembly
    assembly: EvidencePackageAssemblyModel | None = None
    assembly_authorization_refs: tuple[DomainRef, ...] = ()
    if input_artifact_refs and output_artifact_refs and gate_refs:
        parsed_result_refs = []
        if request.parsed_result_ref is not None:
            parsed_result_refs.append(request.parsed_result_ref)
        elif request.parsed_result:
            parsed_result_refs.append(
                DomainRef(ref_id=f"parsed.result.{request.task_id}", ref_type="parsed_result")
            )

        reference_state_ref = None
        if request.reference_state:
            reference_state_ref = DomainRef(
                ref_id=request.reference_state.reference_state_id,
                ref_type="reference_state",
            )

        assembly_authorization_refs = (
            (submit_authorization_ref,) if submit_authorization_ref is not None else ()
        )
        assembly = assemble_evidence_package(
            EvidencePackageAssemblyRequest(
                evidence_package_id=request.evidence_package_id,
                input_refs=input_artifact_refs,
                output_artifact_refs=output_artifact_refs,
                parsed_result_refs=parsed_result_refs,
                analysis_result_refs=[],
                gate_refs=gate_refs,
                gate_statuses=gate_statuses,
                authorization_receipt_refs=list(assembly_authorization_refs),
                reference_state_ref=reference_state_ref,
                evidence_level=request.evidence_level,
                claim_eligibility_ceiling=claim_eligibility_ceiling,
                limitations=list(request.limitations),
            )
        )

    # Build result package
    result_package: ResultPackage | None = None
    if assembly:
        result_package = ResultPackage(
            result_package_id=f"result.package.{request.evidence_package_id}",
            result_state="internal_scientific_review_candidate"
            if not blockers
            else "science_blocked",
            evidence_refs=[assembly.evidence_package.ref()],
            limitations=list(request.limitations),
        )

    # Build provenance graph if assembly exists
    provenance_graph = None
    if assembly and result_package and not blockers:
        # Collect artifact refs by role using artifact_ref() method
        input_refs = tuple(
            art.artifact_ref() for art in artifact_by_kind.values() if art.kind in _INPUT_KINDS
        )
        output_refs = tuple(
            art.artifact_ref()
            for art in artifact_by_kind.values()
            if art.kind in _RAW_OUTPUT_KINDS
        )
        log_refs = tuple(
            art.artifact_ref() for art in artifact_by_kind.values() if art.kind in _LOG_KINDS
        )

        provenance_graph = _build_provenance_graph(
            request=request,
            result_package=result_package,
            input_refs=input_refs,
            output_refs=output_refs,
            log_refs=log_refs,
            gate_refs=gate_refs,
            authorization_refs=assembly_authorization_refs,
        )

    return GaussianProductEvidencePackage(
        contract_version=GAUSSIAN_PRODUCT_EVIDENCE_CONTRACT_VERSION,
        request=request,
        result_package=result_package,
        provenance_graph=provenance_graph,
        claim_eligibility_ceiling=claim_eligibility_ceiling,
        blockers=tuple(blockers),
        warnings=tuple(warnings),
    )


def _check_runner_chain(
    request: GaussianProductEvidenceRequest, *, run_id: str, blockers: list[str]
) -> None:
    # Validate checkpoint chain
    if request.checkpoint_receipt_ref is None:
        _add_blocker(blockers, "checkpoint_receipt_required")
    elif request.checkpoint_receipt_ref.ref_type != "checkpoint_receipt":
        _add_blocker(blockers, "checkpoint_receipt_ref_invalid")

    # Validate runner lifecycle and identity chain. Runner models validate their
    # local identities, but product evidence must also bind every stage to the
    # request's task and the one selected run.
    if not request.terminal_status.is_terminal:
        _add_blocker(blockers, "run_must_be_terminal")

    if (
        request.terminal_status.state != RunnerQueueState.COMPLETED
        or request.terminal_status.failure is not None
    ):
        _add_blocker(blockers, "runner_not_completed")
    if request.submit_result.failure is not None:
        _add_blocker(blockers, "runner_submission_failed")
    if request.collection_result.failure is not None:
        _add_blocker(blockers, "collection_failed")
    if (
        request.collection_result.queue_status.state != RunnerQueueState.COMPLETED
        or request.collection_result.queue_status.failure is not None
    ):
        _add_blocker(blockers, "collection_status_not_completed")
    if request.collection_result.queue_status.state != request.terminal_status.state:
        _add_blocker(blockers, "collection_status_terminal_state_mismatch")

    if request.run_handle.task_id != request.task_id:
        _add_blocker(blockers, "run_handle_task_id_mismatch")
    submitted_run = request.submit_result.run_handle
    if submitted_run is None or submitted_run.run_id != run_id:
        _add_blocker(blockers, "submit_run_id_mismatch")
    elif submitted_run.task_id != request.task_id:
        _add_blocker(blockers, "submit_run_task_id_mismatch")
    if request.submit_result.queue_status.run_id != run_id:
        _add_blocker(blockers, "submit_queue_status_run_id_mismatch")
    if request.terminal_status.run_id != run_id:
        _add_blocker(blockers, "terminal_status_run_id_mismatch")
    if request.collection_result.artifact_bundle.run_id != run_id:
        _add_blocker(blockers, "collection_run_id_mismatch")
    if request.collection_result.queue_status.run_id != run_id:
        _add_blocker(blockers, "collection_status_run_id_mismatch")


def _check_artifact_chain(
    request: GaussianProductEvidenceRequest, *, run_id: str, blockers: list[str]
) -> dict[GaussianEvidenceArtifactKind, GaussianDurableArtifactEvidence]:
    # Validate artifact chain
    artifact_by_kind: dict[GaussianEvidenceArtifactKind, GaussianDurableArtifactEvidence] = {}
    for artifact in request.artifact_evidence:
        if artifact.kind in artifact_by_kind:
            _add_blocker(blockers, f"duplicate_artifact:{artifact.kind.value}")
            continue
        artifact_by_kind[artifact.kind] = artifact
        _validate_runtime_artifact(artifact, run_id=run_id, blockers=blockers)

    missing_artifacts = _REQUIRED_ARTIFACT_KINDS - set(artifact_by_kind)
    for kind in sorted(missing_artifacts, key=lambda k: k.value):
        _add_blocker(blockers, f"missing_artifact_{kind.value}")

    artifact_role_by_id: dict[str, ArtifactRole] = {}
    for artifact in artifact_by_kind.values():
        receipt = artifact.write_receipt.artifact_receipt
        if receipt is None:
            continue
        expected_role = _EXPECTED_ARTIFACT_ROLES.get(artifact.kind)
        if expected_role is None:
            continue
        previous_role = artifact_role_by_id.setdefault(receipt.artifact_id, expected_role)
        if previous_role != expected_role:
            _add_blocker(
                blockers,
                f"artifact_identity_role_collision:{receipt.artifact_id}",
            )

    # Collection must contain exactly one copy of each raw output and must
    # agree with the durable write receipt on the content identity and role.
    collected_artifacts = request.collection_result.artifact_bundle.artifacts
    for kind in sorted(_RAW_OUTPUT_KINDS, key=lambda value: value.value):
        raw_artifact = artifact_by_kind.get(kind)
        if raw_artifact is None:
            continue
        receipt = raw_artifact.write_receipt.artifact_receipt
        if receipt is None:
            _add_blocker(blockers, f"collected_artifact_missing:{kind.value}")
            continue
        matching_collected_artifacts = [
            collected
            for collected in collected_artifacts
            if collected.artifact_id == receipt.artifact_id
            and collected.sha256.lower() == receipt.sha256.lower()
            and collected.byte_size == receipt.byte_size
            and collected.media_type == receipt.media_type
            and collected.role == receipt.role
            and collected.producing_run_id == run_id
        ]
        same_id_artifacts = [
            collected
            for collected in collected_artifacts
            if collected.artifact_id == receipt.artifact_id
        ]
        if not same_id_artifacts:
            _add_blocker(blockers, f"collected_artifact_missing:{kind.value}")
        elif len(matching_collected_artifacts) != 1:
            _add_blocker(blockers, f"collected_artifact_mismatch:{kind.value}")
    return artifact_by_kind


def _check_parser_science_chain(
    request: GaussianProductEvidenceRequest,
    *,
    artifact_by_kind: dict[GaussianEvidenceArtifactKind, GaussianDurableArtifactEvidence],
    blockers: list[str],
) -> None:
    # Validate parser chain
    if request.parsed_result is None:
        _add_blocker(blockers, "parsed_result_required")
    else:
        if request.parsed_result.task_id != request.task_id:
            _add_blocker(blockers, "parsed_result_task_id_mismatch")
        if not request.parsed_result.data.get("normal_termination"):
            _add_blocker(blockers, "gaussian_normal_termination_required")
        known_artifact_ids = {
            receipt.artifact_id
            for artifact in artifact_by_kind.values()
            if (receipt := artifact.write_receipt.artifact_receipt) is not None
        }
        for artifact_ref in request.parsed_result.artifact_refs:
            if artifact_ref not in known_artifact_ids:
                _add_blocker(
                    blockers,
                    f"parsed_result_artifact_ref_missing:{artifact_ref}",
                )
        if not request.parsed_result.artifact_refs:
            _add_blocker(blockers, "parsed_result_artifact_refs_required")
        log_artifact_ids = {
            receipt.artifact_id
            for kind, artifact in artifact_by_kind.items()
            if kind == GaussianEvidenceArtifactKind.LOG_FILE
            and (receipt := artifact.write_receipt.artifact_receipt) is not None
        }
        if log_artifact_ids and not log_artifact_ids.intersection(
            request.parsed_result.artifact_refs
        ):
            _add_blocker(blockers, "parsed_result_log_artifact_ref_required")
        if request.parser_version and request.parsed_result.parser_id != request.parser_version:
            _add_blocker(blockers, "parser_version_mismatch")
        if request.parsed_result_ref is not None and request.parsed_result_ref.ref_type != (
            "parsed_result"
        ):
            _add_blocker(blockers, "parsed_result_ref_invalid")

    if request.parsed_result_ref is not None and request.parsed_result is None:
        _add_blocker(blockers, "parsed_result_ref_without_result")

    if not request.parser_version or not request.parser_version.strip():
        _add_blocker(blockers, "parser_version_required")

    if request.parser_quality_gate is None:
        _add_blocker(blockers, "parser_quality_gate_required")
    elif request.parser_quality_gate.status != GateStatus.PASS:
        _add_blocker(blockers, "parser_quality_gate_failed")

    # Validate reference chain
    if request.reference_state is None:
        _add_blocker(blockers, "reference_state_required")

    if request.method_profile_ref is None:
        _add_blocker(blockers, "method_profile_required")
    elif (
        request.reference_state is not None
        and request.method_profile_ref not in request.reference_state.method_profile_refs
    ):
        _add_blocker(blockers, "method_profile_reference_mismatch")

    # Validate thermochemistry and frequency chains
    if request.thermochemistry_gate is None:
        _add_blocker(blockers, "thermochemistry_gate_required")
    elif request.thermochemistry_gate.status != GateStatus.PASS:
        _add_blocker(blockers, "thermochemistry_gate_failed")

    if request.frequency_gate is None:
        _add_blocker(blockers, "frequency_gate_required")
    elif request.frequency_gate.status != GateStatus.PASS:
        _add_blocker(blockers, "frequency_gate_failed")

    if request.parsed_result_ref is not None:
        for gate_name, gate in (
            ("parser", request.parser_quality_gate),
            ("thermochemistry", request.thermochemistry_gate),
            ("frequency", request.frequency_gate),
        ):
            if gate is not None and request.parsed_result_ref.ref_id not in gate.evidence_refs:
                _add_blocker(blockers, f"{gate_name}_gate_parsed_result_ref_missing")


def _check_authorization_chain(
    request: GaussianProductEvidenceRequest,
    *,
    artifact_by_kind: dict[GaussianEvidenceArtifactKind, GaussianDurableArtifactEvidence],
    blockers: list[str],
) -> DomainRef | None:
    # One authorization receipt must bind the submit, observation, collection,
    # and durable object-store records. Optional lifecycle refs are allowed to be
    # absent, but a present ref may not silently switch authorization scope.
    submit_authorization_ref = request.submit_result.authorization_receipt_ref
    if submit_authorization_ref is None:
        _add_blocker(blockers, "authorization_receipt_required")
    else:
        if (
            submit_authorization_ref.ref_type != "authorization_receipt"
            or not submit_authorization_ref.ref_id.startswith(_AUTHORIZATION_RECEIPT_PREFIX)
        ):
            _add_blocker(blockers, "authorization_receipt_invalid")
        lifecycle_refs = (
            ("submit_queue", request.submit_result.queue_status.authorization_receipt_ref),
            ("terminal", request.terminal_status.authorization_receipt_ref),
            ("collection", request.collection_result.authorization_receipt_ref),
            ("collection_queue", request.collection_result.queue_status.authorization_receipt_ref),
        )
        for label, ref in lifecycle_refs:
            if ref is not None and ref != submit_authorization_ref:
                _add_blocker(blockers, f"authorization_receipt_mismatch:{label}")
        for artifact in artifact_by_kind.values():
            write_ref = artifact.write_receipt.authorization_receipt_ref
            read_ref = artifact.read_receipt.authorization_receipt_ref
            if write_ref != read_ref:
                _add_blocker(
                    blockers,
                    f"artifact_authorization_receipt_mismatch:{artifact.kind.value}",
                )
            for ref in (write_ref, read_ref):
                if (
                    ref.ref_type != "authorization_receipt"
                    or not ref.ref_id.startswith(_AUTHORIZATION_RECEIPT_PREFIX)
                ):
                    _add_blocker(
                        blockers,
                        f"artifact_authorization_receipt_invalid:{artifact.kind.value}",
                    )
    return submit_authorization_ref


def _collect_gates(request: GaussianProductEvidenceRequest) -> list[GateResult]:
    """Collect all gate results from the request."""
    gates = []
    if request.parser_quality_gate:
        gates.append(request.parser_quality_gate)
    if request.thermochemistry_gate:
        gates.append(request.thermochemistry_gate)
    if request.frequency_gate:
        gates.append(request.frequency_gate)
    return gates


def _build_provenance_graph(
    *,
    request: GaussianProductEvidenceRequest,
    result_package: ResultPackage,
    input_refs: tuple[DomainRef, ...],
    output_refs: tuple[DomainRef, ...],
    log_refs: tuple[DomainRef, ...],
    gate_refs: list[DomainRef],
    authorization_refs: tuple[DomainRef, ...],
) -> ProvenanceGraph | None:
    """Build a provenance graph linking all evidence sources to the result package."""
    if not all((input_refs, output_refs, log_refs, gate_refs, authorization_refs)):
        return None

    root_ref = result_package.ref()

    # Build role-ref pairs for all nodes
    role_refs: tuple[tuple[ProvenanceNodeRole, DomainRef], ...] = (
        *((ProvenanceNodeRole.INPUT, ref) for ref in input_refs),
        *((ProvenanceNodeRole.OUTPUT, ref) for ref in output_refs),
        *((ProvenanceNodeRole.LOG, ref) for ref in log_refs),
        *((ProvenanceNodeRole.VALIDATION, ref) for ref in gate_refs),
        *((ProvenanceNodeRole.AUTHORIZATION_RECEIPT, ref) for ref in authorization_refs),
        (
            ProvenanceNodeRole.PRODUCING_NODE,
            DomainRef(ref_id=request.run_handle.run_id, ref_type="run"),
        ),
        (
            ProvenanceNodeRole.EVIDENCE,
            DomainRef(
                ref_id=request.evidence_package_id,
                ref_type="evidence_package",
            ),
        ),
    )
    unique_role_refs: list[tuple[ProvenanceNodeRole, DomainRef]] = []
    seen_role_refs: set[tuple[str, str, str]] = set()
    for role, ref in role_refs:
        key = (role.value, ref.ref_type, ref.ref_id)
        if key not in seen_role_refs:
            seen_role_refs.add(key)
            unique_role_refs.append((role, ref))
    # Note: checkpoint_receipt_ref is not included in provenance graph as it doesn't
    # fit any standard ProvenanceNodeRole. It remains part of the evidence package
    # metadata but is not represented as a separate node.

    return ProvenanceGraph(
        graph_id=f"provenance.graph.{request.evidence_package_id}",
        result_package_id=result_package.result_package_id,
        result_state=result_package.result_state,
        limitations=list(request.limitations),
        nodes=[
            ProvenanceGraphNode(
                ref=root_ref,
                role=ProvenanceNodeRole.RESULT_PACKAGE,
            ),
            *(ProvenanceGraphNode(ref=ref, role=role) for role, ref in unique_role_refs),
        ],
        edges=[
            ProvenanceGraphEdge(
                source_ref=ref,
                target_ref=root_ref,
                relation=ProvenanceRelation(role.value),
            )
            for role, ref in unique_role_refs
        ],
    )
