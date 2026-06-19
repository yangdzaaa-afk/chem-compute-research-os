from __future__ import annotations

from dataclasses import dataclass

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


@dataclass(frozen=True, slots=True)
class DryRunEvidencePacket:
    packet_id: str
    artifact_bundle: ArtifactBundle
    provenance_events: list[ProvenanceEvent]
    evidence_record: EvidenceRecord

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.packet_id, ref_type="dry_run_evidence_packet")


def build_dry_run_evidence_packet(
    *,
    packet_id: str,
    artifact_receipts: list[ArtifactReceipt],
    provenance_events: list[ProvenanceEvent],
    summary: str,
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
        DomainRef(ref_id=receipt.artifact_id, ref_type="artifact")
        for receipt in artifact_receipts
    ]
    provenance_event_refs = [
        DomainRef(ref_id=event.event_id, ref_type="provenance_event")
        for event in provenance_events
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
        metadata={
            "packet_id": packet_id,
            "dry_run": True,
            "artifact_count": len(artifact_receipts),
            "provenance_event_count": len(provenance_events),
        },
    )

    return DryRunEvidencePacket(
        packet_id=packet_id,
        artifact_bundle=ArtifactBundle(run_id=run_id, artifacts=artifact_receipts),
        provenance_events=provenance_events,
        evidence_record=evidence,
    )
