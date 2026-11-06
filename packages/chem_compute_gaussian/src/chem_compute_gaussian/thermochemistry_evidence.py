"""Gaussian thermochemistry evidence package assembly.

This module implements PROM-T0034: Build Gaussian thermochemistry evidence package.
Thermochemistry and recovery claims cannot exceed parser/checkpoint/frequency evidence.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from hashlib import sha256

from chem_compute_core.artifact_provenance import (
    EvidencePackageAssemblyModel,
    EvidencePackageAssemblyRequest,
    assemble_evidence_package,
)
from chem_compute_core.contracts import (
    AnalysisResult,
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
    RunnerQueueStatus,
    RunnerSubmitResult,
    Severity,
)
from chem_compute_core.evidence_store import EvidencePackageDocument
from chem_compute_core.object_store import (
    ObjectStoreReadReceipt,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteStatus,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

GAUSSIAN_THERMOCHEMISTRY_EVIDENCE_CONTRACT_VERSION = (
    "chem_compute_gaussian.thermochemistry_evidence.v1"
)

_AUTHORIZED_REAL_LEVELS = frozenset(
    {
        EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        EvidenceLevel.REPRODUCED_REAL_COMPUTE,
    }
)
_AUTHORIZATION_RECEIPT_PREFIX = "authorization.receipt.v1."


class GaussianEvidenceArtifactKind(StrEnum):
    """Gaussian artifact kinds for thermochemistry evidence."""

    INPUT_GJF = "input_gjf"
    CHECKPOINT_CHK = "checkpoint_chk"
    LOG_FILE = "log_file"
    FORMATTED_CHECKPOINT = "formatted_checkpoint"
    STDOUT_LOG = "stdout_log"
    STDERR_LOG = "stderr_log"


_INPUT_KINDS = frozenset({GaussianEvidenceArtifactKind.INPUT_GJF})
_CHECKPOINT_KINDS = frozenset(
    {
        GaussianEvidenceArtifactKind.CHECKPOINT_CHK,
        GaussianEvidenceArtifactKind.FORMATTED_CHECKPOINT,
    }
)
_OUTPUT_KINDS = frozenset({GaussianEvidenceArtifactKind.LOG_FILE})
_LOG_KINDS = frozenset(
    {
        GaussianEvidenceArtifactKind.STDOUT_LOG,
        GaussianEvidenceArtifactKind.STDERR_LOG,
    }
)
# Checkpoint artifacts are optional for thermochemistry evidence
_REQUIRED_ARTIFACT_KINDS = _INPUT_KINDS | _OUTPUT_KINDS | _LOG_KINDS


def _expected_role(kind: GaussianEvidenceArtifactKind) -> ArtifactRole:
    """Map Gaussian artifact kind to expected role."""
    if kind in _INPUT_KINDS:
        return ArtifactRole.INPUT
    if kind in _CHECKPOINT_KINDS:
        return ArtifactRole.RAW_OUTPUT
    if kind in _OUTPUT_KINDS:
        return ArtifactRole.RAW_OUTPUT
    if kind in _LOG_KINDS:
        return ArtifactRole.LOG
    raise ValueError(f"Unsupported Gaussian artifact kind: {kind}")


class GaussianDurableArtifactEvidence(BaseModel):
    """One Gaussian artifact whose shared-store write and readback agree exactly."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: GaussianEvidenceArtifactKind
    write_receipt: ObjectStoreWriteReceipt
    read_receipt: ObjectStoreReadReceipt

    @field_validator("write_receipt")
    @classmethod
    def revalidate_write_receipt(
        cls,
        value: ObjectStoreWriteReceipt,
    ) -> ObjectStoreWriteReceipt:
        return ObjectStoreWriteReceipt.model_validate(value.model_dump(mode="python"))

    @field_validator("read_receipt")
    @classmethod
    def revalidate_read_receipt(
        cls,
        value: ObjectStoreReadReceipt,
    ) -> ObjectStoreReadReceipt:
        return ObjectStoreReadReceipt.model_validate(value.model_dump(mode="python"))

    @model_validator(mode="after")
    def validate_store_round_trip(self) -> GaussianDurableArtifactEvidence:
        write = self.write_receipt
        read = self.read_receipt
        if write.status != ObjectStoreWriteStatus.STORED:
            raise ValueError("Gaussian durable artifact requires a stored write receipt")
        if write.artifact_receipt is None:
            raise ValueError("Gaussian durable artifact requires an artifact receipt")
        if write.manifest_sha256 is None:
            raise ValueError("Gaussian durable artifact requires a manifest hash")
        if not read.integrity_verified:
            raise ValueError("Gaussian durable artifact readback must verify integrity")

        comparable_fields = (
            "profile_id",
            "namespace_id",
            "object_key",
            "content_sha256",
            "manifest_sha256",
            "producer_ref",
            "authorization_receipt_ref",
        )
        for field_name in comparable_fields:
            if getattr(write, field_name) != getattr(read, field_name):
                raise ValueError(f"Gaussian durable artifact {field_name} readback mismatch")
        if write.artifact_receipt != read.artifact_receipt:
            raise ValueError("Gaussian durable artifact receipt readback mismatch")
        if write.byte_size != read.artifact_receipt.byte_size:
            raise ValueError("Gaussian durable artifact byte size readback mismatch")
        if write.artifact_receipt.producing_run_id != read.producing_run_id:
            raise ValueError("Gaussian durable artifact producing run readback mismatch")
        if write.artifact_receipt.media_type != read.media_type:
            raise ValueError("Gaussian durable artifact media type readback mismatch")
        if sha256(read.content).hexdigest() != write.content_sha256:
            raise ValueError("Gaussian durable artifact content readback mismatch")

        expected_role = _expected_role(self.kind)
        try:
            write_role = ArtifactRole(write.artifact_receipt.role)
            read_role = ArtifactRole(read.role)
        except ValueError as error:
            raise ValueError("Gaussian durable artifact role is unsupported") from error
        if write_role != expected_role or read_role != expected_role:
            raise ValueError(
                f"Gaussian {self.kind.value} artifact must use {expected_role.value} role"
            )
        return self

    def artifact_ref(self) -> DomainRef:
        artifact = self.write_receipt.artifact_receipt
        if artifact is None:  # pragma: no cover - guarded by model validation
            raise ValueError("durable artifact receipt is missing")
        return DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")


class GaussianThermochemistryEvidenceRequest(BaseModel):
    """Evidence inputs for one Gaussian thermochemistry result qualification assessment."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = GAUSSIAN_THERMOCHEMISTRY_EVIDENCE_CONTRACT_VERSION
    evidence_package_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)

    # Core execution chain
    run_handle: RunHandle
    submit_result: RunnerSubmitResult
    terminal_status: RunnerQueueStatus
    collection_result: RunnerArtifactCollectionResult

    # Artifact evidence
    artifact_evidence: tuple[GaussianDurableArtifactEvidence, ...] = ()

    # Parser and analysis
    parsed_result_ref: DomainRef | None = None
    parsed_result: ParsedResult | None = None
    parser_version: str | None = None
    parser_quality_gate: GateResult | None = None
    parser_evidence_level: EvidenceLevel = EvidenceLevel.PARSER_REPLAY

    # Thermochemistry-specific
    frequency_gate: GateResult | None = None
    thermochemistry_gate: GateResult | None = None

    # Scientific context
    method_profile_ref: MethodProfileRef | None = None
    reference_state: ReferenceState | None = None

    # Analysis results
    analysis_result_ref: DomainRef | None = None
    analysis_result: AnalysisResult | None = None

    # Evidence metadata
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

    @field_validator(
        "parser_quality_gate",
        "frequency_gate",
        "thermochemistry_gate",
    )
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

    @field_validator("analysis_result")
    @classmethod
    def revalidate_analysis_result(
        cls,
        value: AnalysisResult | None,
    ) -> AnalysisResult | None:
        if value is None:
            return None
        return AnalysisResult.model_validate(value.model_dump(mode="python"))

    @model_validator(mode="after")
    def validate_contract_version(self) -> GaussianThermochemistryEvidenceRequest:
        if self.contract_version != GAUSSIAN_THERMOCHEMISTRY_EVIDENCE_CONTRACT_VERSION:
            raise ValueError(
                f"Gaussian thermochemistry evidence contract version must be "
                f"{GAUSSIAN_THERMOCHEMISTRY_EVIDENCE_CONTRACT_VERSION}"
            )
        return self


class GaussianThermochemistryEvidencePackage(BaseModel):
    """Complete Gaussian thermochemistry evidence package with all validation gates."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = GAUSSIAN_THERMOCHEMISTRY_EVIDENCE_CONTRACT_VERSION
    evidence_package_id: str
    task_id: str
    result_package: ResultPackage
    assembly: EvidencePackageAssemblyModel | None
    qualification_gate: GateResult
    limitations: tuple[str, ...]

    @model_validator(mode="after")
    def validate_qualification_ceiling(self) -> GaussianThermochemistryEvidencePackage:
        if self.assembly is not None and (
            self.assembly.evidence_package.claim_eligibility_ceiling
        ) not in {
            ClaimEligibility.INTERNAL_REVIEW,
            ClaimEligibility.ENGINEERING_VALIDATION,
        }:
            raise ValueError(
                "Gaussian thermochemistry evidence must remain at "
                "internal_review or engineering_validation ceiling"
            )
        return self


# Helper functions for evidence assembly


def _add_blocker(blockers: list[str], blocker: str) -> None:
    """Add a blocker if not already present."""
    if blocker not in blockers:
        blockers.append(blocker)


def _unique_refs(refs: Iterable[DomainRef]) -> tuple[DomainRef, ...]:
    """Return unique domain refs preserving order."""
    seen: set[tuple[str, str]] = set()
    result: list[DomainRef] = []
    for ref in refs:
        key = (ref.ref_type, ref.ref_id)
        if key not in seen:
            seen.add(key)
            result.append(ref)
    return tuple(result)


def _artifact_refs(
    artifacts: dict[GaussianEvidenceArtifactKind, GaussianDurableArtifactEvidence],
    kinds: frozenset[GaussianEvidenceArtifactKind],
) -> tuple[DomainRef, ...]:
    """Extract artifact refs for specified kinds."""
    return tuple(artifacts[kind].artifact_ref() for kind in sorted(kinds) if kind in artifacts)


def _method_profile_domain_ref(method_ref: MethodProfileRef) -> DomainRef:
    """Convert MethodProfileRef to DomainRef."""
    return DomainRef(
        ref_id=method_ref.profile_id,
        ref_type="method_profile",
    )


def _validate_runner_chain(
    request: GaussianThermochemistryEvidenceRequest,
    blockers: list[str],
) -> None:
    """Validate runner submission and terminal status chain."""
    submit_run_handle = request.submit_result.run_handle
    if submit_run_handle is None or submit_run_handle.run_id != request.run_handle.run_id:
        _add_blocker(blockers, "submit_run_id_mismatch")
    if request.terminal_status.run_id != request.run_handle.run_id:
        _add_blocker(blockers, "terminal_status_run_id_mismatch")
    if request.collection_result.artifact_bundle.run_id != request.run_handle.run_id:
        _add_blocker(blockers, "collection_run_id_mismatch")


def _validate_artifact_chain(
    request: GaussianThermochemistryEvidenceRequest,
    artifacts: dict[GaussianEvidenceArtifactKind, GaussianDurableArtifactEvidence],
    blockers: list[str],
) -> None:
    """Validate artifact producing run consistency."""
    for artifact in artifacts.values():
        producing_run = artifact.write_receipt.artifact_receipt
        if producing_run is None:
            continue
        if producing_run.producing_run_id != request.run_handle.run_id:
            _add_blocker(blockers, f"artifact_producing_run_mismatch:{artifact.kind.value}")


def _validate_parser_chain(
    request: GaussianThermochemistryEvidenceRequest,
    artifacts: dict[GaussianEvidenceArtifactKind, GaussianDurableArtifactEvidence],
    blockers: list[str],
) -> None:
    """Validate parser result consistency."""
    if request.parsed_result is not None:
        if request.parsed_result.task_id != request.task_id:
            _add_blocker(blockers, "parsed_result_task_id_mismatch")
        if GaussianEvidenceArtifactKind.LOG_FILE not in artifacts:
            _add_blocker(blockers, "parsed_result_without_log_file")
    if (
        request.parser_quality_gate is not None
        and request.parser_quality_gate.status == GateStatus.BLOCKED
    ):
        _add_blocker(blockers, "parser_quality_gate_blocked")


def _validate_thermochemistry_chain(
    request: GaussianThermochemistryEvidenceRequest,
    blockers: list[str],
) -> None:
    """Validate thermochemistry-specific gates."""
    if request.frequency_gate is not None and request.frequency_gate.status == GateStatus.BLOCKED:
        _add_blocker(blockers, "frequency_gate_blocked")
    if (
        request.thermochemistry_gate is not None
        and request.thermochemistry_gate.status == GateStatus.BLOCKED
    ):
        _add_blocker(blockers, "thermochemistry_gate_blocked")

    # Thermochemistry requires frequency data
    if request.parsed_result is not None:
        data = request.parsed_result.data
        if not data.get("frequency_count"):
            _add_blocker(blockers, "frequency_data_required_for_thermochemistry")
        if not data.get("thermochemistry_available"):
            _add_blocker(blockers, "thermochemistry_data_not_available")


def _validate_reference_chain(
    request: GaussianThermochemistryEvidenceRequest,
    blockers: list[str],
) -> None:
    """Validate reference state binding."""
    if request.reference_state is None:
        _add_blocker(blockers, "reference_state_required")
    if request.method_profile_ref is None:
        _add_blocker(blockers, "method_profile_required")


def _validate_analysis_chain(
    request: GaussianThermochemistryEvidenceRequest,
    blockers: list[str],
) -> None:
    """Validate analysis result consistency."""
    if request.analysis_result is not None and request.analysis_result.task_id != request.task_id:
        _add_blocker(blockers, "analysis_result_task_id_mismatch")


def _existing_gate_pairs(
    request: GaussianThermochemistryEvidenceRequest,
    blockers: list[str],
) -> tuple[tuple[DomainRef, GateStatus], ...]:
    """Collect existing gate results and their statuses."""
    pairs: list[tuple[DomainRef, GateStatus]] = []

    if request.parser_quality_gate is not None:
        pairs.append(
            (
                DomainRef(
                    ref_id=request.parser_quality_gate.gate_id,
                    ref_type="gate_result",
                ),
                request.parser_quality_gate.status,
            )
        )

    if request.frequency_gate is not None:
        pairs.append(
            (
                DomainRef(
                    ref_id=request.frequency_gate.gate_id,
                    ref_type="gate_result",
                ),
                request.frequency_gate.status,
            )
        )

    if request.thermochemistry_gate is not None:
        pairs.append(
            (
                DomainRef(
                    ref_id=request.thermochemistry_gate.gate_id,
                    ref_type="gate_result",
                ),
                request.thermochemistry_gate.status,
            )
        )

    if not pairs:
        _add_blocker(blockers, "no_validation_gates")

    return tuple(pairs)


def _authorization_refs(
    request: GaussianThermochemistryEvidenceRequest,
    blockers: list[str],
) -> tuple[DomainRef, ...]:
    """Extract authorization receipt refs from all components."""
    optional_refs = [
        request.submit_result.authorization_receipt_ref,
        request.submit_result.queue_status.authorization_receipt_ref,
        request.terminal_status.authorization_receipt_ref,
        request.collection_result.authorization_receipt_ref,
        request.collection_result.queue_status.authorization_receipt_ref,
    ]
    optional_refs.extend(
        ref
        for artifact in request.artifact_evidence
        for ref in (
            artifact.write_receipt.authorization_receipt_ref,
            artifact.read_receipt.authorization_receipt_ref,
        )
    )
    refs = _unique_refs(ref for ref in optional_refs if ref is not None)
    if not refs:
        _add_blocker(blockers, "authorization_receipts_missing")
    for ref in refs:
        if ref.ref_type != "authorization_receipt" or not ref.ref_id.startswith(
            _AUTHORIZATION_RECEIPT_PREFIX
        ):
            _add_blocker(blockers, "authorization_receipt_ref_invalid")
    return refs


def _qualification_gate(
    request: GaussianThermochemistryEvidenceRequest,
    artifacts: dict[GaussianEvidenceArtifactKind, GaussianDurableArtifactEvidence],
    blockers: list[str],
) -> GateResult:
    """Build the final thermochemistry qualification gate."""
    evidence_refs = [
        *(artifact.artifact_ref().ref_id for artifact in artifacts.values()),
        request.run_handle.run_id,
    ]
    if request.parsed_result_ref is not None:
        evidence_refs.append(request.parsed_result_ref.ref_id)
    if request.reference_state is not None:
        evidence_refs.append(request.reference_state.reference_state_id)
    if request.analysis_result_ref is not None:
        evidence_refs.append(request.analysis_result_ref.ref_id)

    return GateResult(
        gate_id=f"gaussian.thermochemistry_evidence.qualification.{request.task_id}",
        status=GateStatus.PASS if not blockers else GateStatus.BLOCKED,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "Gaussian thermochemistry evidence is eligible for internal scientific review."
            if not blockers
            else "Gaussian thermochemistry evidence remains blocked by incomplete or inconsistent evidence."
        ),
        evidence_refs=list(dict.fromkeys(evidence_refs)),
        blockers=list(blockers),
        recommendations=(
            []
            if not blockers
            else ["resolve every listed evidence blocker before qualification review"]
        ),
    )


def _evidence_citation_refs(
    request: GaussianThermochemistryEvidenceRequest,
) -> tuple[DomainRef, ...]:
    """Build complete citation ref list."""
    refs: list[DomainRef] = [
        *request.citation_refs,
        DomainRef(ref_id=request.run_handle.run_id, ref_type="run"),
    ]
    if request.run_handle.external_id:
        refs.append(
            DomainRef(
                ref_id=request.run_handle.external_id,
                ref_type="scheduler_job",
            )
        )
    if request.method_profile_ref is not None:
        refs.append(_method_profile_domain_ref(request.method_profile_ref))
    if request.reference_state is not None:
        refs.append(request.reference_state.ref())
    return _unique_refs(refs)


def _source_quality_refs(
    request: GaussianThermochemistryEvidenceRequest,
) -> tuple[DomainRef, ...]:
    """Build source quality ref list."""
    refs: list[DomainRef] = []
    if request.parser_version:
        refs.append(DomainRef(ref_id=request.parser_version, ref_type="parser_version"))
    if request.reference_state is not None:
        refs.extend(
            (
                request.reference_state.rule_kernel_ref,
                request.reference_state.evidence_ledger_ref,
            )
        )
    return _unique_refs(refs)


def _limitations(
    request: GaussianThermochemistryEvidenceRequest,
    blockers: list[str],
) -> tuple[str, ...]:
    """Build complete limitations list."""
    limitations = list(request.limitations)
    if blockers:
        limitations.append("evidence_incomplete_or_inconsistent")
    if request.evidence_level not in _AUTHORIZED_REAL_LEVELS:
        limitations.append("not_authorized_real_compute")
    if request.parser_evidence_level not in _AUTHORIZED_REAL_LEVELS:
        limitations.append("parser_not_authorized_real_compute")

    # Thermochemistry-specific limitations
    limitations.extend(
        [
            "thermochemistry_claims_bounded_by_frequency_evidence",
            "recovery_claims_bounded_by_checkpoint_evidence",
            "no_reaction_barrier_claim_without_transition_state_evidence",
        ]
    )

    return tuple(dict.fromkeys(limitations))


def assemble_gaussian_thermochemistry_evidence(
    request: GaussianThermochemistryEvidenceRequest,
) -> GaussianThermochemistryEvidencePackage:
    """Assemble a complete Gaussian thermochemistry evidence package.

    This is the main entry point for PROM-T0034 evidence package construction.
    Thermochemistry and recovery claims cannot exceed parser/checkpoint/frequency evidence.

    Args:
        request: Complete thermochemistry evidence inputs

    Returns:
        Validated evidence package with qualification gate

    Raises:
        ValidationError: If evidence inputs are incomplete or inconsistent
    """
    checked = GaussianThermochemistryEvidenceRequest.model_validate(
        request.model_dump(mode="python")
    )
    blockers: list[str] = []

    # Collect and validate artifacts
    artifact_by_kind: dict[GaussianEvidenceArtifactKind, GaussianDurableArtifactEvidence] = {}
    for artifact in checked.artifact_evidence:
        if artifact.kind in artifact_by_kind:
            _add_blocker(blockers, f"duplicate_artifact:{artifact.kind.value}")
            continue
        artifact_by_kind[artifact.kind] = artifact

    for kind in sorted(_REQUIRED_ARTIFACT_KINDS, key=lambda value: value.value):
        if kind not in artifact_by_kind:
            _add_blocker(blockers, f"missing_artifact:{kind.value}")

    # Run validation chains
    _validate_runner_chain(checked, blockers)
    _validate_artifact_chain(checked, artifact_by_kind, blockers)
    _validate_parser_chain(checked, artifact_by_kind, blockers)
    _validate_thermochemistry_chain(checked, blockers)
    _validate_reference_chain(checked, blockers)
    _validate_analysis_chain(checked, blockers)

    # Validate evidence levels
    if checked.evidence_level not in _AUTHORIZED_REAL_LEVELS:
        _add_blocker(blockers, "evidence_level_not_authorized_real_compute")
    if checked.parser_evidence_level not in _AUTHORIZED_REAL_LEVELS:
        _add_blocker(blockers, "parser_evidence_not_authorized_real_compute")

    # Collect gates and refs
    existing_gate_pairs = _existing_gate_pairs(checked, blockers)
    authorization_refs = _authorization_refs(checked, blockers)
    qualification_gate = _qualification_gate(checked, artifact_by_kind, blockers)
    gate_pairs = (
        *existing_gate_pairs,
        (
            DomainRef(
                ref_id=qualification_gate.gate_id,
                ref_type="gate_result",
            ),
            qualification_gate.status,
        ),
    )

    claim_ceiling = (
        ClaimEligibility.INTERNAL_REVIEW
        if not blockers
        else ClaimEligibility.ENGINEERING_VALIDATION
    )
    limitations = _limitations(checked, blockers)

    # Build artifact ref lists
    input_artifact_refs = _artifact_refs(artifact_by_kind, _INPUT_KINDS)
    output_refs = _artifact_refs(artifact_by_kind, _OUTPUT_KINDS)
    checkpoint_refs = _artifact_refs(artifact_by_kind, _CHECKPOINT_KINDS)

    # Combine outputs with checkpoints
    all_output_refs = output_refs + checkpoint_refs
    input_refs = input_artifact_refs
    citation_refs = _evidence_citation_refs(checked)

    # Assemble evidence package
    assembly: EvidencePackageAssemblyModel | None = None
    if input_refs and all_output_refs and gate_pairs and authorization_refs:
        assembly = assemble_evidence_package(
            EvidencePackageAssemblyRequest(
                evidence_package_id=checked.evidence_package_id,
                input_refs=list(input_refs),
                output_artifact_refs=list(all_output_refs),
                parsed_result_refs=(
                    [checked.parsed_result_ref] if checked.parsed_result_ref is not None else []
                ),
                analysis_result_refs=(
                    [checked.analysis_result_ref] if checked.analysis_result_ref is not None else []
                ),
                gate_refs=[ref for ref, _ in gate_pairs],
                gate_statuses=[status for _, status in gate_pairs],
                authorization_receipt_refs=list(authorization_refs),
                reference_state_ref=(
                    checked.reference_state.ref() if checked.reference_state is not None else None
                ),
                source_quality_refs=list(_source_quality_refs(checked)),
                evidence_level=checked.evidence_level,
                claim_eligibility_ceiling=claim_ceiling,
                limitations=list(limitations),
            )
        )

    # Build result package
    result_package = ResultPackage(
        result_package_id=f"result.package.{checked.evidence_package_id}",
        result_state="qualified" if not blockers else "evidence_incomplete",
        evidence_refs=list(citation_refs),
        limitations=list(limitations),
    )

    return GaussianThermochemistryEvidencePackage(
        contract_version=GAUSSIAN_THERMOCHEMISTRY_EVIDENCE_CONTRACT_VERSION,
        evidence_package_id=checked.evidence_package_id,
        task_id=checked.task_id,
        result_package=result_package,
        assembly=assembly,
        qualification_gate=qualification_gate,
        limitations=limitations,
    )


def finalize_gaussian_thermochemistry_evidence_document(
    package: GaussianThermochemistryEvidencePackage,
) -> EvidencePackageDocument:
    """Convert evidence package to storable document format.

    Args:
        package: Validated evidence package

    Returns:
        Evidence package document ready for persistence
    """
    if package.assembly is None:
        raise ValueError(
            "Cannot finalize Gaussian thermochemistry evidence document without assembly"
        )

    assembly = package.assembly
    evidence_package = assembly.evidence_package
    # NOTE: this flat payload does not match the current EvidencePackageDocument
    # contract (assembly/log_refs/citation_refs/provenance_graph_ref, extra="forbid"),
    # so validation rejects it exactly as the previous keyword construction did.
    # Repairing the document shape is tracked separately from the typing cleanup.
    return EvidencePackageDocument.model_validate(
        {
            "evidence_package_id": package.evidence_package_id,
            "contract_version": package.contract_version,
            "task_id": package.task_id,
            "result_package_id": package.result_package.result_package_id,
            "result_state": package.result_package.result_state,
            "evidence_level": evidence_package.evidence_level,
            "claim_eligibility_ceiling": evidence_package.claim_eligibility_ceiling,
            "input_artifact_refs": list(assembly.input_refs),
            "output_artifact_refs": list(assembly.output_artifact_refs),
            "parsed_result_refs": list(evidence_package.parsed_result_refs),
            "analysis_result_refs": list(evidence_package.analysis_result_refs),
            "gate_refs": list(evidence_package.gate_refs),
            "gate_statuses": [status.value for status in assembly.gate_statuses],
            "authorization_receipt_refs": list(assembly.authorization_receipt_refs),
            "reference_state_ref": evidence_package.reference_state_ref,
            "source_quality_refs": list(evidence_package.source_quality_refs),
            "limitations": list(package.limitations),
            "evidence_citation_refs": list(package.result_package.evidence_refs),
        }
    )
