from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field, field_validator

from chem_compute_core.contracts import (
    ArtifactBundle,
    ArtifactReceipt,
    ArtifactRole,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    EvidenceRecord,
    ProvenanceEvent,
)

DRY_RUN_EVIDENCE_LIMITATIONS = [
    "not accepted scientific-result evidence",
    "No real compute, object-store write, database write, or claim release was executed.",
]

LOCAL_EVIDENCE_CEILINGS = {"dry_run", "fixture_replay", "parser_replay", "local_preview"}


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
