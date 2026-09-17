from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from hashlib import sha256
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from chem_compute_core.contracts import (
    ArtifactBundle,
    ArtifactReceipt,
    ArtifactRole,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    EvidencePackage,
    EvidenceRecord,
    GateStatus,
    ProvenanceEvent,
)

DRY_RUN_EVIDENCE_LIMITATIONS = [
    "not accepted scientific-result evidence",
    "No real compute, object-store write, database write, or claim release was executed.",
]

LOCAL_EVIDENCE_CEILINGS = {"dry_run", "fixture_replay", "parser_replay", "local_preview"}


class ArtifactProvenanceAuditStatus(StrEnum):
    IMPLEMENTED = "implemented"
    PARTIAL = "partial"
    MISSING = "missing"


@dataclass(frozen=True)
class ArtifactProvenanceContractFinding:
    coverage_area: str
    status: ArtifactProvenanceAuditStatus
    source_anchors: tuple[str, ...]
    required_refs: tuple[str, ...]
    implemented_refs: tuple[str, ...] = ()
    missing_refs: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


ARTIFACT_PROVENANCE_SOURCE_ANCHORS = (
    "03_执行与数据/02_结果_证据_历史层.md:14",
    "03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3",
    "07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3",
)


class ArtifactReceiptCreate(BaseModel):
    artifact_receipt_id: str = Field(min_length=1)
    uri: str = Field(min_length=1)
    sha256: str
    byte_size: int = Field(ge=0)
    media_type: str = Field(min_length=1)
    artifact_role: str = Field(min_length=1)
    producer_ref: str = Field(min_length=1)
    run_ref: str | None = None
    qualification_ceiling: str = "dry_run"
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("sha256")
    @classmethod
    def validate_sha256(cls, sha256: str) -> str:
        if len(sha256) != 64 or any(char not in "0123456789abcdefABCDEF" for char in sha256):
            raise ValueError("sha256 must be 64 hexadecimal characters")
        return sha256.lower()

    @field_validator("qualification_ceiling")
    @classmethod
    def validate_qualification_ceiling(cls, qualification_ceiling: str) -> str:
        if qualification_ceiling not in LOCAL_EVIDENCE_CEILINGS:
            raise ValueError("qualification_ceiling exceeds local fixture boundary")
        return qualification_ceiling


class ArtifactReceiptModel(ArtifactReceiptCreate):
    pass


class ContentAddressedArtifactReferenceCreate(BaseModel):
    content: bytes = Field(min_length=1)
    media_type: str = Field(min_length=1)
    logical_role: str = Field(min_length=1)
    storage_location: str = Field(min_length=1)
    producing_node_ref: str = Field(min_length=1)
    producing_run_ref: str | None = None
    expected_sha256: str | None = None
    qualification_ceiling: str = "dry_run"

    @field_validator("expected_sha256")
    @classmethod
    def validate_expected_sha256(cls, expected_sha256: str | None) -> str | None:
        if expected_sha256 is None:
            return None
        return ArtifactReceiptCreate.validate_sha256(expected_sha256)

    @field_validator("qualification_ceiling")
    @classmethod
    def validate_reference_qualification_ceiling(cls, qualification_ceiling: str) -> str:
        return ArtifactReceiptCreate.validate_qualification_ceiling(qualification_ceiling)


class ContentAddressedArtifactReferenceModel(BaseModel):
    artifact_ref_id: str = Field(min_length=1)
    sha256: str
    byte_size: int = Field(ge=0)
    media_type: str = Field(min_length=1)
    logical_role: str = Field(min_length=1)
    storage_location: str = Field(min_length=1)
    producing_node_ref: str = Field(min_length=1)
    producing_run_ref: str | None = None
    qualification_ceiling: str = "dry_run"

    @field_validator("sha256")
    @classmethod
    def validate_reference_sha256(cls, digest: str) -> str:
        return ArtifactReceiptCreate.validate_sha256(digest)

    @field_validator("qualification_ceiling")
    @classmethod
    def validate_model_qualification_ceiling(cls, qualification_ceiling: str) -> str:
        return ArtifactReceiptCreate.validate_qualification_ceiling(qualification_ceiling)


class EvidencePackageAssemblyRequest(BaseModel):
    evidence_package_id: str = Field(min_length=1)
    input_refs: list[DomainRef] = Field(min_length=1)
    output_artifact_refs: list[DomainRef] = Field(min_length=1)
    parsed_result_refs: list[DomainRef] = Field(default_factory=list)
    analysis_result_refs: list[DomainRef] = Field(default_factory=list)
    gate_refs: list[DomainRef] = Field(min_length=1)
    gate_statuses: list[GateStatus] = Field(default_factory=list)
    authorization_receipt_refs: list[DomainRef] = Field(default_factory=list)
    reference_state_ref: DomainRef | None = None
    source_quality_refs: list[DomainRef] = Field(default_factory=list)
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    claim_eligibility_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    limitations: list[str] = Field(default_factory=lambda: list(DRY_RUN_EVIDENCE_LIMITATIONS))

    @model_validator(mode="after")
    def validate_traceability(self) -> EvidencePackageAssemblyRequest:
        if len(self.gate_statuses) != len(self.gate_refs):
            raise ValueError("gate status count must match gate refs")
        return self


class EvidencePackageAssemblyModel(BaseModel):
    evidence_package: EvidencePackage
    input_refs: list[DomainRef] = Field(min_length=1)
    output_artifact_refs: list[DomainRef] = Field(min_length=1)
    gate_statuses: list[GateStatus] = Field(min_length=1)
    authorization_receipt_refs: list[DomainRef] = Field(default_factory=list)


class EvidenceLineageQueryResult(BaseModel):
    nodes: tuple[tuple[str, str, str], ...]
    edges: tuple[tuple[str, str, str], ...]
    warnings: tuple[str, ...] = ()
    read_only: bool = True
    side_effects: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DryRunEvidencePacket:
    packet_id: str
    artifact_bundle: ArtifactBundle
    provenance_events: list[ProvenanceEvent]
    evidence_record: EvidenceRecord
    context_refs: list[DomainRef] = field(default_factory=list)
    context_metadata: dict[str, Any] = field(default_factory=dict)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.packet_id, ref_type="dry_run_evidence_packet")


def build_artifact_receipt(request: ArtifactReceiptCreate) -> ArtifactReceiptModel:
    return ArtifactReceiptModel(**request.model_dump())


def build_content_addressed_artifact_reference(
    request: ContentAddressedArtifactReferenceCreate,
) -> ContentAddressedArtifactReferenceModel:
    digest = sha256(request.content).hexdigest()
    if request.expected_sha256 is not None and request.expected_sha256 != digest:
        raise ValueError("content hash mismatch")
    return ContentAddressedArtifactReferenceModel(
        artifact_ref_id=f"artifact.sha256.{digest}",
        sha256=digest,
        byte_size=len(request.content),
        media_type=request.media_type,
        logical_role=request.logical_role,
        storage_location=request.storage_location,
        producing_node_ref=request.producing_node_ref,
        producing_run_ref=request.producing_run_ref,
        qualification_ceiling=request.qualification_ceiling,
    )


def assemble_evidence_package(
    request: EvidencePackageAssemblyRequest,
) -> EvidencePackageAssemblyModel:
    evidence_package = EvidencePackage(
        evidence_package_id=request.evidence_package_id,
        artifact_refs=request.output_artifact_refs,
        parsed_result_refs=request.parsed_result_refs,
        analysis_result_refs=request.analysis_result_refs,
        gate_refs=request.gate_refs,
        reference_state_ref=request.reference_state_ref,
        source_quality_refs=request.source_quality_refs,
        evidence_level=request.evidence_level,
        claim_eligibility_ceiling=request.claim_eligibility_ceiling,
        limitations=request.limitations,
    )
    return EvidencePackageAssemblyModel(
        evidence_package=evidence_package,
        input_refs=list(request.input_refs),
        output_artifact_refs=list(request.output_artifact_refs),
        gate_statuses=list(request.gate_statuses),
        authorization_receipt_refs=list(request.authorization_receipt_refs),
    )


def query_evidence_lineage(
    assembly: EvidencePackageAssemblyModel,
) -> EvidenceLineageQueryResult:
    package = assembly.evidence_package
    nodes: list[tuple[str, str, str]] = [
        (package.evidence_package_id, "evidence_package", "evidence_package"),
    ]
    edges: list[tuple[str, str, str]] = []

    def add_ref(ref: DomainRef, role: str, relation: str) -> None:
        nodes.append((ref.ref_id, ref.ref_type, role))
        edges.append((ref.ref_id, package.evidence_package_id, relation))

    for ref in assembly.input_refs:
        add_ref(ref, "input", "input")
    for ref in assembly.output_artifact_refs:
        add_ref(ref, "output_artifact", "output_artifact")
    for ref in package.parsed_result_refs:
        add_ref(ref, "parsed_result", "parsed_result")
    for ref in package.analysis_result_refs:
        add_ref(ref, "analysis_result", "analysis_result")
    for ref in assembly.authorization_receipt_refs:
        add_ref(ref, "authorization_receipt", "authorization_receipt")
    for ref in package.source_quality_refs:
        add_ref(ref, "source_quality", "source_quality")
    if package.reference_state_ref is not None:
        add_ref(package.reference_state_ref, "reference_state", "reference_state")

    for gate_ref, status in zip(package.gate_refs, assembly.gate_statuses, strict=True):
        add_ref(gate_ref, "validation_gate", f"validation_status:{status.value}")

    warnings: list[str] = []
    if not assembly.authorization_receipt_refs:
        warnings.append("missing_authorization_receipt_refs")
    if package.reference_state_ref is None:
        warnings.append("missing_reference_state_ref")
    if not package.source_quality_refs:
        warnings.append("missing_source_quality_refs")
    for gate_ref, status in zip(package.gate_refs, assembly.gate_statuses, strict=True):
        if status != GateStatus.PASS:
            warnings.append(f"validation_not_passed:{gate_ref.ref_id}:{status.value}")

    unique_nodes = tuple(dict.fromkeys(nodes))
    return EvidenceLineageQueryResult(
        nodes=unique_nodes,
        edges=tuple(edges),
        warnings=tuple(warnings),
    )


def audit_artifact_provenance_contracts() -> tuple[ArtifactProvenanceContractFinding, ...]:
    anchors = ARTIFACT_PROVENANCE_SOURCE_ANCHORS
    return (
        ArtifactProvenanceContractFinding(
            coverage_area="artifact_identity",
            status=ArtifactProvenanceAuditStatus.IMPLEMENTED,
            source_anchors=anchors,
            required_refs=(
                "ArtifactReceipt.artifact_id",
                "ArtifactReceiptCreate.artifact_receipt_id",
            ),
            implemented_refs=(
                "ArtifactReceipt.artifact_id",
                "ArtifactReceiptCreate.artifact_receipt_id",
            ),
        ),
        ArtifactProvenanceContractFinding(
            coverage_area="content_hash",
            status=ArtifactProvenanceAuditStatus.IMPLEMENTED,
            source_anchors=anchors,
            required_refs=(
                "ArtifactReceipt.sha256",
                "ArtifactReceiptCreate.sha256",
            ),
            implemented_refs=(
                "ArtifactReceipt.sha256",
                "ArtifactReceiptCreate.sha256",
            ),
        ),
        ArtifactProvenanceContractFinding(
            coverage_area="lineage_links",
            status=ArtifactProvenanceAuditStatus.IMPLEMENTED,
            source_anchors=anchors,
            required_refs=(
                "ArtifactReceipt.producing_run_id",
                "ArtifactReceiptCreate.producer_ref",
                "ArtifactReceiptCreate.run_ref",
                "ContentAddressedArtifactReferenceModel.producing_node_ref",
                "ProvenanceEvent.artifact_refs",
                "ProvenanceEvent.parent_event_refs",
            ),
            implemented_refs=(
                "ArtifactReceipt.producing_run_id",
                "ArtifactReceiptCreate.producer_ref",
                "ArtifactReceiptCreate.run_ref",
                "ContentAddressedArtifactReferenceModel.producing_node_ref",
                "ProvenanceEvent.artifact_refs",
                "ProvenanceEvent.parent_event_refs",
            ),
            notes=(
                "Stable content-addressed artifact refs remain pure DTOs; no store writes occur.",
            ),
        ),
        ArtifactProvenanceContractFinding(
            coverage_area="evidence_level",
            status=ArtifactProvenanceAuditStatus.IMPLEMENTED,
            source_anchors=anchors,
            required_refs=(
                "EvidenceRecord.level",
                "ProvenanceEventCreate.evidence_level",
            ),
            implemented_refs=(
                "EvidenceRecord.level",
                "ProvenanceEventCreate.evidence_level",
            ),
        ),
        ArtifactProvenanceContractFinding(
            coverage_area="evidence_package_fields",
            status=ArtifactProvenanceAuditStatus.IMPLEMENTED,
            source_anchors=anchors,
            required_refs=(
                "EvidencePackage.artifact_refs",
                "EvidencePackage.parsed_result_refs",
                "EvidencePackage.analysis_result_refs",
                "EvidencePackage.gate_refs",
                "EvidencePackage.reference_state_ref",
                "EvidencePackage.source_quality_refs",
                "EvidencePackage.evidence_level",
                "EvidencePackage.claim_eligibility_ceiling",
                "EvidencePackage.limitations",
            ),
            implemented_refs=(
                "EvidenceRecord.artifact_refs",
                "EvidenceRecord.gate_refs",
                "EvidenceRecord.level",
                "EvidenceRecord.claim_eligibility",
                "EvidenceRecord.limitations",
                "EvidencePackageAssemblyRequest.output_artifact_refs",
                "EvidencePackageAssemblyRequest.parsed_result_refs",
                "EvidencePackageAssemblyRequest.analysis_result_refs",
                "EvidencePackageAssemblyRequest.gate_refs",
                "EvidencePackageAssemblyRequest.reference_state_ref",
                "EvidencePackageAssemblyRequest.source_quality_refs",
                "EvidencePackageAssemblyRequest.evidence_level",
                "EvidencePackageAssemblyRequest.claim_eligibility_ceiling",
                "EvidencePackageAssemblyRequest.limitations",
                "DryRunEvidencePacket.evidence_record",
            ),
            notes=(
                "Evidence package assembly remains pure DTO construction; no store writes occur.",
            ),
        ),
    )


def build_dry_run_evidence_packet(
    *,
    packet_id: str,
    artifact_receipts: list[ArtifactReceipt],
    provenance_events: list[ProvenanceEvent],
    summary: str,
    context_refs: list[DomainRef] | None = None,
    context_metadata: dict[str, Any] | None = None,
) -> DryRunEvidencePacket:
    if not artifact_receipts:
        raise ValueError("dry-run evidence packets require at least one artifact receipt")
    if not provenance_events:
        raise ValueError("dry-run evidence packets require at least one provenance event")

    artifact_ids = [receipt.artifact_id for receipt in artifact_receipts]
    if len(artifact_ids) != len(set(artifact_ids)):
        raise ValueError("dry-run evidence packet artifact IDs must be unique")

    event_ids = [event.event_id for event in provenance_events]
    if len(event_ids) != len(set(event_ids)):
        raise ValueError("dry-run evidence packet provenance event IDs must be unique")

    event_artifact_ids = {
        artifact_ref.ref_id
        for event in provenance_events
        for artifact_ref in event.artifact_refs
        if artifact_ref.ref_type == "artifact"
    }
    missing_artifact_ids = sorted(set(artifact_ids) - event_artifact_ids)
    if missing_artifact_ids:
        raise ValueError(
            "dry-run evidence packet provenance events must reference every artifact: "
            + ", ".join(missing_artifact_ids)
        )

    run_ids = {
        receipt.producing_run_id for receipt in artifact_receipts if receipt.producing_run_id
    }
    run_id = run_ids.pop() if len(run_ids) == 1 else packet_id

    artifact_refs = [
        DomainRef(ref_id=receipt.artifact_id, ref_type="artifact") for receipt in artifact_receipts
    ]
    provenance_event_refs = [
        DomainRef(ref_id=event.event_id, ref_type="provenance_event") for event in provenance_events
    ]
    packet_context_refs = list(context_refs or [])
    packet_context_metadata = dict(context_metadata or {})
    evidence_metadata = {
        "packet_id": packet_id,
        "dry_run": True,
        "artifact_count": len(artifact_receipts),
        "provenance_event_count": len(provenance_events),
    }
    evidence_metadata.update(packet_context_metadata)
    if packet_context_refs:
        evidence_metadata["context_refs"] = [
            _domain_ref_metadata(ref) for ref in packet_context_refs
        ]
    evidence = EvidenceRecord(
        evidence_id=f"{packet_id}.evidence",
        level=EvidenceLevel.DRY_RUN,
        claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
        artifact_refs=artifact_refs,
        artifact_roles=[ArtifactRole(receipt.role) for receipt in artifact_receipts],
        provenance_event_refs=provenance_event_refs,
        extraction_method="dry-run.artifact-provenance-packet",
        summary=summary,
        limitations=DRY_RUN_EVIDENCE_LIMITATIONS,
        metadata=evidence_metadata,
    )

    return DryRunEvidencePacket(
        packet_id=packet_id,
        artifact_bundle=ArtifactBundle(run_id=run_id, artifacts=artifact_receipts),
        provenance_events=provenance_events,
        evidence_record=evidence,
        context_refs=packet_context_refs,
        context_metadata=packet_context_metadata,
    )


def _domain_ref_metadata(ref: DomainRef) -> dict[str, str]:
    return {
        "id": ref.ref_id,
        "type": ref.ref_type,
    }
