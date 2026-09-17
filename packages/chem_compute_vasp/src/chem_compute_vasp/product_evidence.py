from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from hashlib import sha256
from typing import Literal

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
    RunnerQueueState,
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
from chem_compute_core.provenance_store import (
    ProvenanceGraph,
    ProvenanceGraphEdge,
    ProvenanceGraphNode,
    ProvenanceGraphStorageRef,
    ProvenanceNodeRole,
    ProvenanceRelation,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_vasp.materialization import VaspFinalInputMaterializationReceipt
from chem_compute_vasp.task_families import QualificationBoundaryError

VASP_PRODUCT_EVIDENCE_CONTRACT_VERSION = "chem_compute_vasp.product_evidence.v1"

_AUTHORIZED_REAL_LEVELS = frozenset(
    {
        EvidenceLevel.AUTHORIZED_REAL_COMPUTE,
        EvidenceLevel.REPRODUCED_REAL_COMPUTE,
    }
)
_AUTHORIZATION_RECEIPT_PREFIX = "authorization.receipt.v1."


class VaspEvidenceArtifactKind(StrEnum):
    POSCAR = "poscar"
    INCAR = "incar"
    KPOINTS = "kpoints"
    POTCAR_MANIFEST = "potcar_manifest"
    OUTCAR = "outcar"
    OSZICAR = "oszicar"
    VASPRUN_XML = "vasprun_xml"
    CONTCAR = "contcar"
    STDOUT_LOG = "stdout_log"
    STDERR_LOG = "stderr_log"


_INPUT_KINDS = frozenset(
    {
        VaspEvidenceArtifactKind.POSCAR,
        VaspEvidenceArtifactKind.INCAR,
        VaspEvidenceArtifactKind.KPOINTS,
        VaspEvidenceArtifactKind.POTCAR_MANIFEST,
    }
)
_RAW_OUTPUT_KINDS = frozenset(
    {
        VaspEvidenceArtifactKind.OUTCAR,
        VaspEvidenceArtifactKind.OSZICAR,
        VaspEvidenceArtifactKind.VASPRUN_XML,
        VaspEvidenceArtifactKind.CONTCAR,
    }
)
_LOG_KINDS = frozenset(
    {
        VaspEvidenceArtifactKind.STDOUT_LOG,
        VaspEvidenceArtifactKind.STDERR_LOG,
    }
)
_REQUIRED_ARTIFACT_KINDS = _INPUT_KINDS | _RAW_OUTPUT_KINDS | _LOG_KINDS
_MATERIALIZATION_FILE_KINDS = {
    "POSCAR": VaspEvidenceArtifactKind.POSCAR,
    "INCAR": VaspEvidenceArtifactKind.INCAR,
    "KPOINTS": VaspEvidenceArtifactKind.KPOINTS,
    "POTCAR.manifest.json": VaspEvidenceArtifactKind.POTCAR_MANIFEST,
}


class VaspDurableArtifactEvidence(BaseModel):
    """One VASP artifact whose shared-store write and readback agree exactly."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: VaspEvidenceArtifactKind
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
    def validate_store_round_trip(self) -> VaspDurableArtifactEvidence:
        write = self.write_receipt
        read = self.read_receipt
        if write.status != ObjectStoreWriteStatus.STORED:
            raise ValueError("VASP durable artifact requires a stored write receipt")
        if write.artifact_receipt is None:
            raise ValueError("VASP durable artifact requires an artifact receipt")
        if write.manifest_sha256 is None:
            raise ValueError("VASP durable artifact requires a manifest hash")
        if not read.integrity_verified:
            raise ValueError("VASP durable artifact readback must verify integrity")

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
                raise ValueError(f"VASP durable artifact {field_name} readback mismatch")
        if write.artifact_receipt != read.artifact_receipt:
            raise ValueError("VASP durable artifact receipt readback mismatch")
        if write.byte_size != read.artifact_receipt.byte_size:
            raise ValueError("VASP durable artifact byte size readback mismatch")
        if write.artifact_receipt.producing_run_id != read.producing_run_id:
            raise ValueError("VASP durable artifact producing run readback mismatch")
        if write.artifact_receipt.media_type != read.media_type:
            raise ValueError("VASP durable artifact media type readback mismatch")
        if sha256(read.content).hexdigest() != write.content_sha256:
            raise ValueError("VASP durable artifact content readback mismatch")

        expected_role = _expected_role(self.kind)
        try:
            write_role = ArtifactRole(write.artifact_receipt.role)
            read_role = ArtifactRole(read.role)
        except ValueError as error:
            raise ValueError("VASP durable artifact role is unsupported") from error
        if write_role != expected_role or read_role != expected_role:
            raise ValueError(f"VASP {self.kind.value} artifact must use {expected_role.value} role")
        return self

    def artifact_ref(self) -> DomainRef:
        artifact = self.write_receipt.artifact_receipt
        if artifact is None:  # pragma: no cover - guarded by model validation
            raise QualificationBoundaryError("durable artifact receipt is missing")
        return DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")


class VaspProductEvidenceRequest(BaseModel):
    """Evidence inputs for one VASP result qualification assessment."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = VASP_PRODUCT_EVIDENCE_CONTRACT_VERSION
    evidence_package_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    materialization_receipt: VaspFinalInputMaterializationReceipt
    run_handle: RunHandle
    submit_result: RunnerSubmitResult
    terminal_status: RunnerQueueStatus
    collection_result: RunnerArtifactCollectionResult
    artifact_evidence: tuple[VaspDurableArtifactEvidence, ...] = ()
    parsed_result_ref: DomainRef | None = None
    parsed_result: ParsedResult | None = None
    parser_version: str | None = None
    parser_quality_gate: GateResult | None = None
    parser_evidence_level: EvidenceLevel = EvidenceLevel.PARSER_REPLAY
    method_profile_ref: MethodProfileRef | None = None
    reference_state: ReferenceState | None = None
    convergence_gate: GateResult | None = None
    analysis_result_ref: DomainRef | None = None
    analysis_result: AnalysisResult | None = None
    evidence_level: EvidenceLevel = EvidenceLevel.REMOTE_RECEIPT
    citation_refs: tuple[DomainRef, ...] = Field(min_length=1)
    limitations: tuple[str, ...] = Field(min_length=1)

    @field_validator("materialization_receipt")
    @classmethod
    def revalidate_materialization(
        cls,
        value: VaspFinalInputMaterializationReceipt,
    ) -> VaspFinalInputMaterializationReceipt:
        return VaspFinalInputMaterializationReceipt.model_validate(value.model_dump(mode="python"))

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
        values: tuple[VaspDurableArtifactEvidence, ...],
    ) -> tuple[VaspDurableArtifactEvidence, ...]:
        return tuple(
            VaspDurableArtifactEvidence.model_validate(value.model_dump(mode="python"))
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

    @field_validator("parser_quality_gate", "convergence_gate")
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
    def validate_contract_version(self) -> VaspProductEvidenceRequest:
        if self.contract_version != VASP_PRODUCT_EVIDENCE_CONTRACT_VERSION:
            raise ValueError("VASP product evidence contract version mismatch")
        return self


class VaspProductEvidencePackage(BaseModel):
    """Qualification result plus shared evidence/provenance objects ready for storage."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = VASP_PRODUCT_EVIDENCE_CONTRACT_VERSION
    task_id: str
    run_id: str
    evidence_level: EvidenceLevel
    claim_eligibility_ceiling: ClaimEligibility
    qualification_gate: GateResult
    blockers: tuple[str, ...] = ()
    limitations: tuple[str, ...] = Field(min_length=1)
    assembly: EvidencePackageAssemblyModel | None = None
    result_package: ResultPackage | None = None
    provenance_graph: ProvenanceGraph | None = None
    log_refs: tuple[DomainRef, ...] = ()
    citation_refs: tuple[DomainRef, ...] = Field(min_length=1)
    document_ready: bool = False
    internal_scientific_report_eligible: bool = False
    scientific_success: Literal[False] = False
    accepted_claim_permitted: Literal[False] = False
    external_release_permitted: Literal[False] = False
    claim_release_performed: Literal[False] = False
    capability_promotion_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_qualification_ceiling(self) -> VaspProductEvidencePackage:
        if self.contract_version != VASP_PRODUCT_EVIDENCE_CONTRACT_VERSION:
            raise ValueError("VASP product evidence contract version mismatch")
        passed = self.qualification_gate.status == GateStatus.PASS
        if passed != (not self.blockers):
            raise ValueError("VASP product qualification gate must mirror blockers")
        if tuple(self.qualification_gate.blockers) != self.blockers:
            raise ValueError("VASP product qualification blockers must be immutable")
        if self.internal_scientific_report_eligible != passed:
            raise ValueError("VASP internal report eligibility must mirror qualification")
        expected_ceiling = (
            ClaimEligibility.INTERNAL_REVIEW if passed else ClaimEligibility.ENGINEERING_VALIDATION
        )
        if self.claim_eligibility_ceiling != expected_ceiling:
            raise ValueError("VASP claim ceiling must be derived from qualification")
        expected_document_ready = all(
            value is not None
            for value in (self.assembly, self.result_package, self.provenance_graph)
        ) and bool(self.log_refs)
        if self.document_ready != expected_document_ready:
            raise ValueError("VASP document readiness must mirror assembled objects")
        if self.assembly is not None:
            package = self.assembly.evidence_package
            if package.claim_eligibility_ceiling != self.claim_eligibility_ceiling:
                raise ValueError("VASP assembly claim ceiling mismatch")
            if package.evidence_level != self.evidence_level:
                raise ValueError("VASP assembly evidence level mismatch")
        if (
            self.result_package is not None
            and self.provenance_graph is not None
            and self.result_package.result_package_id != self.provenance_graph.result_package_id
        ):
            raise ValueError("VASP result package and provenance graph mismatch")
        return self


def assemble_vasp_product_evidence(
    request: VaspProductEvidenceRequest,
) -> VaspProductEvidencePackage:
    checked = VaspProductEvidenceRequest.model_validate(request.model_dump(mode="python"))
    blockers: list[str] = []

    artifact_by_kind: dict[VaspEvidenceArtifactKind, VaspDurableArtifactEvidence] = {}
    for artifact in checked.artifact_evidence:
        if artifact.kind in artifact_by_kind:
            _add_blocker(blockers, f"duplicate_artifact:{artifact.kind.value}")
            continue
        artifact_by_kind[artifact.kind] = artifact
    for kind in sorted(_REQUIRED_ARTIFACT_KINDS, key=lambda value: value.value):
        if kind not in artifact_by_kind:
            _add_blocker(blockers, f"missing_artifact:{kind.value}")

    _validate_materialization_chain(checked, artifact_by_kind, blockers)
    _validate_runner_chain(checked, blockers)
    _validate_artifact_chain(checked, artifact_by_kind, blockers)
    _validate_parser_chain(checked, artifact_by_kind, blockers)
    _validate_reference_chain(checked, blockers)
    _validate_convergence_chain(checked, blockers)
    _validate_analysis_chain(checked, blockers)

    if checked.evidence_level not in _AUTHORIZED_REAL_LEVELS:
        _add_blocker(blockers, "evidence_level_not_authorized_real_compute")
    if checked.parser_evidence_level not in _AUTHORIZED_REAL_LEVELS:
        _add_blocker(blockers, "parser_evidence_not_authorized_real_compute")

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

    input_artifact_refs = _artifact_refs(artifact_by_kind, _INPUT_KINDS)
    raw_output_refs = _artifact_refs(artifact_by_kind, _RAW_OUTPUT_KINDS)
    log_refs = _artifact_refs(artifact_by_kind, _LOG_KINDS)
    output_refs = raw_output_refs
    input_refs = input_artifact_refs
    citation_refs = _evidence_citation_refs(checked)

    assembly: EvidencePackageAssemblyModel | None = None
    if input_refs and output_refs and gate_pairs and authorization_refs:
        assembly = assemble_evidence_package(
            EvidencePackageAssemblyRequest(
                evidence_package_id=checked.evidence_package_id,
                input_refs=list(input_refs),
                output_artifact_refs=list(output_refs),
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

    result_package: ResultPackage | None = None
    provenance_graph: ProvenanceGraph | None = None
    if assembly is not None:
        result_package = ResultPackage(
            result_package_id=f"result.package.{checked.evidence_package_id}",
            result_state=(
                "internal_scientific_review_candidate" if not blockers else "science_blocked"
            ),
            evidence_refs=[assembly.evidence_package.ref()],
            limitations=list(limitations),
        )
        provenance_graph = _build_provenance_graph(
            checked=checked,
            result_package=result_package,
            input_refs=input_artifact_refs,
            output_refs=raw_output_refs,
            log_refs=log_refs,
            gate_refs=tuple(ref for ref, _ in gate_pairs),
            authorization_refs=authorization_refs,
            limitations=limitations,
        )

    document_ready = (
        assembly is not None
        and result_package is not None
        and provenance_graph is not None
        and bool(log_refs)
    )
    return VaspProductEvidencePackage(
        task_id=checked.task_id,
        run_id=checked.run_handle.run_id,
        evidence_level=checked.evidence_level,
        claim_eligibility_ceiling=claim_ceiling,
        qualification_gate=qualification_gate,
        blockers=tuple(blockers),
        limitations=limitations,
        assembly=assembly,
        result_package=result_package,
        provenance_graph=provenance_graph,
        log_refs=log_refs,
        citation_refs=citation_refs,
        document_ready=document_ready,
        internal_scientific_report_eligible=not blockers,
    )


def finalize_vasp_product_evidence_document(
    package: VaspProductEvidencePackage,
    *,
    provenance_graph_ref: ProvenanceGraphStorageRef,
) -> EvidencePackageDocument:
    checked = VaspProductEvidencePackage.model_validate(package.model_dump(mode="python"))
    storage_ref = ProvenanceGraphStorageRef.model_validate(
        provenance_graph_ref.model_dump(mode="python")
    )
    if not checked.document_ready:
        raise QualificationBoundaryError(
            "VASP product evidence package is not ready for durable storage"
        )
    if checked.assembly is None or checked.provenance_graph is None:
        raise QualificationBoundaryError("VASP product evidence assembly is missing")
    if storage_ref.graph_id != checked.provenance_graph.graph_id:
        raise QualificationBoundaryError(
            "VASP product evidence provenance storage ref does not match its graph"
        )
    return EvidencePackageDocument(
        assembly=checked.assembly,
        log_refs=checked.log_refs,
        citation_refs=checked.citation_refs,
        provenance_graph_ref=storage_ref,
    )


def _validate_materialization_chain(
    request: VaspProductEvidenceRequest,
    artifacts: dict[VaspEvidenceArtifactKind, VaspDurableArtifactEvidence],
    blockers: list[str],
) -> None:
    receipt = request.materialization_receipt
    if receipt.task_id != request.task_id:
        _add_blocker(blockers, "materialization_task_mismatch")
    if receipt.materialized_input_bundle.task_id != request.task_id:
        _add_blocker(blockers, "materialized_input_bundle_task_mismatch")
    materialized_by_kind = {
        _MATERIALIZATION_FILE_KINDS[item.relative_path]: item
        for item in receipt.files
        if item.relative_path in _MATERIALIZATION_FILE_KINDS
    }
    for kind in _INPUT_KINDS:
        artifact = artifacts.get(kind)
        materialized = materialized_by_kind.get(kind)
        if artifact is None or materialized is None:
            continue
        if artifact.write_receipt.content_sha256 != materialized.content_sha256:
            _add_blocker(blockers, f"materialized_input_hash_mismatch:{kind.value}")
        if artifact.write_receipt.byte_size != materialized.byte_size:
            _add_blocker(blockers, f"materialized_input_size_mismatch:{kind.value}")


def _validate_runner_chain(
    request: VaspProductEvidenceRequest,
    blockers: list[str],
) -> None:
    handle = request.run_handle
    run_id = handle.run_id
    if handle.task_id != request.task_id:
        _add_blocker(blockers, "run_handle_task_mismatch")
    if not handle.external_id:
        _add_blocker(blockers, "scheduler_job_id_missing")
    if request.submit_result.run_handle is None:
        _add_blocker(blockers, "submit_run_handle_missing")
    elif request.submit_result.run_handle != handle:
        _add_blocker(blockers, "submit_run_handle_mismatch")
    if request.submit_result.queue_status.run_id != run_id:
        _add_blocker(blockers, "submit_run_id_mismatch")
    if request.submit_result.authorization_receipt_ref is None:
        _add_blocker(blockers, "submit_authorization_receipt_missing")
    if request.submit_result.queue_status.authorization_receipt_ref is None:
        _add_blocker(blockers, "submit_status_authorization_receipt_missing")

    terminal = request.terminal_status
    if terminal.run_id != run_id:
        _add_blocker(blockers, "terminal_run_id_mismatch")
    if terminal.state != RunnerQueueState.COMPLETED or terminal.failure is not None:
        _add_blocker(blockers, "runner_not_completed")
    if not terminal.scheduler_state:
        _add_blocker(blockers, "terminal_scheduler_state_missing")
    if terminal.authorization_receipt_ref is None:
        _add_blocker(blockers, "terminal_authorization_receipt_missing")

    collection = request.collection_result
    if collection.artifact_bundle.run_id != run_id:
        _add_blocker(blockers, "collection_run_id_mismatch")
    if collection.queue_status.run_id != run_id:
        _add_blocker(blockers, "collection_status_run_id_mismatch")
    if collection.queue_status.state != RunnerQueueState.COMPLETED:
        _add_blocker(blockers, "collection_status_not_completed")
    if collection.failure is not None:
        _add_blocker(blockers, "collection_failed")
    if collection.authorization_receipt_ref is None:
        _add_blocker(blockers, "collection_authorization_receipt_missing")
    if collection.queue_status.authorization_receipt_ref is None:
        _add_blocker(blockers, "collection_status_authorization_receipt_missing")


def _validate_artifact_chain(
    request: VaspProductEvidenceRequest,
    artifacts: dict[VaspEvidenceArtifactKind, VaspDurableArtifactEvidence],
    blockers: list[str],
) -> None:
    run_id = request.run_handle.run_id
    collected = {
        (artifact.sha256, artifact.byte_size)
        for artifact in request.collection_result.artifact_bundle.artifacts
    }
    for kind in _RAW_OUTPUT_KINDS | _LOG_KINDS:
        artifact = artifacts.get(kind)
        if artifact is None:
            continue
        source = artifact.write_receipt.artifact_receipt
        if source is None:  # pragma: no cover - guarded by model validation
            continue
        if source.producing_run_id != run_id:
            _add_blocker(blockers, f"artifact_run_mismatch:{kind.value}")
        if (
            kind in _RAW_OUTPUT_KINDS
            and (
                source.sha256,
                source.byte_size,
            )
            not in collected
        ):
            _add_blocker(blockers, f"artifact_not_bound_to_collection:{kind.value}")


def _validate_parser_chain(
    request: VaspProductEvidenceRequest,
    artifacts: dict[VaspEvidenceArtifactKind, VaspDurableArtifactEvidence],
    blockers: list[str],
) -> None:
    parser_values = (
        request.parsed_result_ref,
        request.parsed_result,
        request.parser_version,
        request.parser_quality_gate,
    )
    if any(value is None for value in parser_values):
        _add_blocker(blockers, "parser_evidence_missing")
        return
    parsed_ref = request.parsed_result_ref
    parsed = request.parsed_result
    parser_version = request.parser_version
    parser_gate = request.parser_quality_gate
    if (
        parsed_ref is None or parsed is None or parser_version is None or parser_gate is None
    ):  # pragma: no cover - narrowed above
        return
    if parsed_ref.ref_type != "parsed_result":
        _add_blocker(blockers, "parsed_result_ref_type_mismatch")
    if parsed.task_id != request.task_id:
        _add_blocker(blockers, "parsed_result_task_mismatch")
    if parsed.parser_id != parser_version:
        _add_blocker(blockers, "parser_version_mismatch")
    expected_artifact_ids = {
        artifact.artifact_ref().ref_id
        for kind, artifact in artifacts.items()
        if kind in _RAW_OUTPUT_KINDS
    }
    if not expected_artifact_ids.issubset(set(parsed.artifact_refs)):
        _add_blocker(blockers, "parser_artifact_chain_incomplete")
    required_gate_evidence = {parsed_ref.ref_id, *expected_artifact_ids}
    if not required_gate_evidence.issubset(set(parser_gate.evidence_refs)):
        _add_blocker(blockers, "parser_gate_evidence_chain_incomplete")
    if parser_gate.status != GateStatus.PASS:
        _add_blocker(blockers, "parser_quality_gate_not_passed")


def _validate_reference_chain(
    request: VaspProductEvidenceRequest,
    blockers: list[str],
) -> None:
    if request.method_profile_ref is None:
        _add_blocker(blockers, "method_profile_missing")
    reference = request.reference_state
    if reference is None:
        _add_blocker(blockers, "reference_state_missing")
        return
    if (
        request.method_profile_ref is not None
        and request.method_profile_ref not in reference.method_profile_refs
    ):
        _add_blocker(blockers, "reference_state_method_profile_mismatch")
    if reference.evidence_ledger_ref.ref_type != "evidence_ledger":
        _add_blocker(blockers, "reference_state_evidence_ledger_invalid")
    if reference.source_object_ref is None:
        _add_blocker(blockers, "reference_state_source_missing")
    if not reference.unit_system:
        _add_blocker(blockers, "reference_state_unit_system_missing")
    if not reference.condition_refs:
        _add_blocker(blockers, "reference_state_conditions_missing")
    if reference.consistency_policy_ref is None:
        _add_blocker(blockers, "reference_state_consistency_policy_missing")


def _validate_convergence_chain(
    request: VaspProductEvidenceRequest,
    blockers: list[str],
) -> None:
    gate = request.convergence_gate
    if gate is None:
        _add_blocker(blockers, "convergence_gate_missing")
        return
    if gate.status != GateStatus.PASS:
        _add_blocker(blockers, "convergence_gate_not_passed")
    if request.parsed_result_ref is None or (
        request.parsed_result_ref.ref_id not in gate.evidence_refs
    ):
        _add_blocker(blockers, "convergence_gate_parser_binding_missing")
    if request.parsed_result is None:
        _add_blocker(blockers, "convergence_parsed_result_missing")
        return
    convergence = request.parsed_result.data.get("convergence_summary", {})
    if not isinstance(convergence, dict) or not convergence.get("ionic_converged", False):
        _add_blocker(blockers, "ionic_convergence_not_proven")


def _validate_analysis_chain(
    request: VaspProductEvidenceRequest,
    blockers: list[str],
) -> None:
    if request.analysis_result_ref is None or request.analysis_result is None:
        _add_blocker(blockers, "analysis_evidence_missing")
        return
    if request.analysis_result_ref.ref_type != "analysis_result":
        _add_blocker(blockers, "analysis_result_ref_type_mismatch")
    analysis = request.analysis_result
    if analysis.task_id != request.task_id:
        _add_blocker(blockers, "analysis_result_task_mismatch")
    if not analysis.gate_results:
        _add_blocker(blockers, "analysis_gate_missing")
    elif any(gate.status != GateStatus.PASS for gate in analysis.gate_results):
        _add_blocker(blockers, "analysis_gate_not_passed")

    summary = analysis.summary
    expected_summary = {
        "run_id": request.run_handle.run_id,
        "parsed_result_ref": (
            request.parsed_result_ref.ref_id if request.parsed_result_ref is not None else None
        ),
        "reference_state_ref": (
            request.reference_state.reference_state_id
            if request.reference_state is not None
            else None
        ),
        "method_profile_id": (
            request.method_profile_ref.profile_id
            if request.method_profile_ref is not None
            else None
        ),
        "method_profile_version": (
            request.method_profile_ref.version if request.method_profile_ref is not None else None
        ),
    }
    if any(summary.get(key) != value for key, value in expected_summary.items()):
        _add_blocker(blockers, "analysis_chain_mismatch")
    expected_evidence = {
        value
        for value in (
            expected_summary["parsed_result_ref"],
            expected_summary["reference_state_ref"],
            request.convergence_gate.gate_id if request.convergence_gate is not None else None,
        )
        if value is not None
    }
    observed_evidence = {
        evidence_ref for gate in analysis.gate_results for evidence_ref in gate.evidence_refs
    }
    if not expected_evidence.issubset(observed_evidence):
        _add_blocker(blockers, "analysis_evidence_chain_incomplete")


def _existing_gate_pairs(
    request: VaspProductEvidenceRequest,
    blockers: list[str],
) -> tuple[tuple[DomainRef, GateStatus], ...]:
    gates: list[GateResult] = []
    if request.parser_quality_gate is not None:
        gates.append(request.parser_quality_gate)
    if request.convergence_gate is not None:
        gates.append(request.convergence_gate)
    if request.analysis_result is not None:
        gates.extend(request.analysis_result.gate_results)
    pairs: list[tuple[DomainRef, GateStatus]] = []
    seen: set[str] = set()
    for gate in gates:
        if gate.gate_id in seen:
            _add_blocker(blockers, f"duplicate_gate:{gate.gate_id}")
            continue
        seen.add(gate.gate_id)
        pairs.append((DomainRef(ref_id=gate.gate_id, ref_type="gate_result"), gate.status))
    return tuple(pairs)


def _authorization_refs(
    request: VaspProductEvidenceRequest,
    blockers: list[str],
) -> tuple[DomainRef, ...]:
    optional_refs = [
        request.materialization_receipt.authorization_receipt_ref,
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
    request: VaspProductEvidenceRequest,
    artifacts: dict[VaspEvidenceArtifactKind, VaspDurableArtifactEvidence],
    blockers: list[str],
) -> GateResult:
    evidence_refs = [
        *(artifact.artifact_ref().ref_id for artifact in artifacts.values()),
        request.materialization_receipt.receipt_id,
        request.run_handle.run_id,
    ]
    if request.parsed_result_ref is not None:
        evidence_refs.append(request.parsed_result_ref.ref_id)
    if request.reference_state is not None:
        evidence_refs.append(request.reference_state.reference_state_id)
    if request.analysis_result_ref is not None:
        evidence_refs.append(request.analysis_result_ref.ref_id)
    return GateResult(
        gate_id=f"vasp.product_evidence.qualification.{request.task_id}",
        status=GateStatus.PASS if not blockers else GateStatus.BLOCKED,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "VASP product evidence is eligible for internal scientific review."
            if not blockers
            else "VASP product evidence remains blocked by incomplete or inconsistent evidence."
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
    request: VaspProductEvidenceRequest,
) -> tuple[DomainRef, ...]:
    refs: list[DomainRef] = [
        *request.citation_refs,
        DomainRef(
            ref_id=request.materialization_receipt.receipt_id,
            ref_type="vasp_final_input_materialization_receipt",
        ),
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
    request: VaspProductEvidenceRequest,
) -> tuple[DomainRef, ...]:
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


def _build_provenance_graph(
    *,
    checked: VaspProductEvidenceRequest,
    result_package: ResultPackage,
    input_refs: tuple[DomainRef, ...],
    output_refs: tuple[DomainRef, ...],
    log_refs: tuple[DomainRef, ...],
    gate_refs: tuple[DomainRef, ...],
    authorization_refs: tuple[DomainRef, ...],
    limitations: tuple[str, ...],
) -> ProvenanceGraph | None:
    if not all((input_refs, output_refs, log_refs, gate_refs, authorization_refs)):
        return None
    root_ref = result_package.ref()
    role_refs: tuple[tuple[ProvenanceNodeRole, DomainRef], ...] = (
        *((ProvenanceNodeRole.INPUT, ref) for ref in input_refs),
        *((ProvenanceNodeRole.OUTPUT, ref) for ref in output_refs),
        *((ProvenanceNodeRole.LOG, ref) for ref in log_refs),
        *((ProvenanceNodeRole.VALIDATION, ref) for ref in gate_refs),
        *((ProvenanceNodeRole.AUTHORIZATION_RECEIPT, ref) for ref in authorization_refs),
        (
            ProvenanceNodeRole.PRODUCING_NODE,
            DomainRef(ref_id=checked.run_handle.run_id, ref_type="run"),
        ),
        (
            ProvenanceNodeRole.EVIDENCE,
            DomainRef(
                ref_id=checked.evidence_package_id,
                ref_type="evidence_package",
            ),
        ),
    )
    return ProvenanceGraph(
        graph_id=f"provenance.graph.{checked.evidence_package_id}",
        result_package_id=result_package.result_package_id,
        result_state=result_package.result_state,
        limitations=list(limitations),
        nodes=[
            ProvenanceGraphNode(
                ref=root_ref,
                role=ProvenanceNodeRole.RESULT_PACKAGE,
            ),
            *(ProvenanceGraphNode(ref=ref, role=role) for role, ref in role_refs),
        ],
        edges=[
            ProvenanceGraphEdge(
                source_ref=ref,
                target_ref=root_ref,
                relation=ProvenanceRelation(role.value),
            )
            for role, ref in role_refs
        ],
    )


def _artifact_refs(
    artifacts: dict[VaspEvidenceArtifactKind, VaspDurableArtifactEvidence],
    kinds: frozenset[VaspEvidenceArtifactKind],
) -> tuple[DomainRef, ...]:
    return tuple(
        artifacts[kind].artifact_ref()
        for kind in sorted(kinds, key=lambda value: value.value)
        if kind in artifacts
    )


def _limitations(
    request: VaspProductEvidenceRequest,
    blockers: list[str],
) -> tuple[str, ...]:
    values = [
        *request.limitations,
        "Qualification PASS permits internal scientific review only; it is not scientific success or claim release.",
        "Accepted claims, external release, and capability promotion require separate review gates.",
        *(f"qualification blocker: {blocker}" for blocker in blockers),
    ]
    return tuple(dict.fromkeys(values))


def _method_profile_domain_ref(profile: MethodProfileRef) -> DomainRef:
    return DomainRef(
        ref_id=f"{profile.profile_id}@{profile.version}",
        ref_type="method_profile",
    )


def _expected_role(kind: VaspEvidenceArtifactKind) -> ArtifactRole:
    if kind in _INPUT_KINDS:
        return ArtifactRole.RENDERED_INPUT
    if kind in _LOG_KINDS:
        return ArtifactRole.LOG
    return ArtifactRole.RAW_OUTPUT


def _unique_refs(refs: Iterable[DomainRef]) -> tuple[DomainRef, ...]:
    unique: dict[tuple[str, str], DomainRef] = {}
    for ref in refs:
        checked = DomainRef.model_validate(ref.model_dump(mode="python"))
        unique[(checked.ref_type, checked.ref_id)] = checked
    return tuple(unique.values())


def _add_blocker(blockers: list[str], blocker: str) -> None:
    if blocker not in blockers:
        blockers.append(blocker)
