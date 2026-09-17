import pytest
from chem_compute_core.artifact_provenance import build_dry_run_evidence_packet
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    ProvenanceEvent,
    ProvenanceEventKind,
)


def test_dry_run_evidence_packet_links_artifacts_provenance_and_evidence() -> None:
    receipt = ArtifactReceipt(
        artifact_id="art.dry-run.report",
        uri="memory://dry-run/report.json",
        sha256="0" * 64,
        byte_size=128,
        media_type="application/json",
        role=ArtifactRole.EVIDENCE_PACKET,
        producing_run_id="run.dry-run",
    )
    event = ProvenanceEvent(
        event_id="prov.artifact-registered",
        kind=ProvenanceEventKind.ARTIFACT_REGISTERED,
        run_ref=DomainRef(ref_id="run.dry-run", ref_type="run"),
        artifact_refs=[DomainRef(ref_id=receipt.artifact_id, ref_type="artifact")],
    )

    packet = build_dry_run_evidence_packet(
        packet_id="packet.artifact-provenance.dry-run",
        artifact_receipts=[receipt],
        provenance_events=[event],
        summary="Dry-run artifact provenance packet validates contract wiring only.",
    )

    assert packet.packet_id == "packet.artifact-provenance.dry-run"
    assert packet.artifact_bundle.run_id == "run.dry-run"
    assert packet.artifact_bundle.artifacts == [receipt]
    assert packet.provenance_events == [event]
    assert packet.evidence_record.level == EvidenceLevel.DRY_RUN
    assert packet.evidence_record.claim_eligibility == ClaimEligibility.ENGINEERING_VALIDATION
    assert packet.evidence_record.artifact_refs == [
        DomainRef(ref_id="art.dry-run.report", ref_type="artifact")
    ]
    assert packet.evidence_record.provenance_event_refs == [
        DomainRef(ref_id="prov.artifact-registered", ref_type="provenance_event")
    ]
    assert packet.evidence_record.artifact_roles == [ArtifactRole.EVIDENCE_PACKET]
    assert "not accepted scientific-result evidence" in packet.evidence_record.limitations


def test_dry_run_evidence_packet_rejects_unlinked_artifacts() -> None:
    receipt = ArtifactReceipt(
        artifact_id="art.unlinked",
        uri="memory://dry-run/unlinked.json",
        sha256="1" * 64,
        byte_size=32,
        media_type="application/json",
        role=ArtifactRole.REPORT,
    )
    event = ProvenanceEvent(
        event_id="prov.empty",
        kind=ProvenanceEventKind.ARTIFACT_REGISTERED,
        artifact_refs=[],
    )

    with pytest.raises(ValueError, match="must reference every artifact"):
        build_dry_run_evidence_packet(
            packet_id="packet.invalid",
            artifact_receipts=[receipt],
            provenance_events=[event],
            summary="Invalid dry-run packet with incomplete lineage.",
        )


def test_dry_run_evidence_packet_carries_local_execution_context_refs() -> None:
    receipt = ArtifactReceipt(
        artifact_id="art.local.execution.noop_log",
        uri="memory://local-execution/noop-log",
        sha256="2" * 64,
        byte_size=64,
        media_type="text/plain",
        role=ArtifactRole.LOG,
        producing_run_id="run.noop.local.execution",
    )
    event = ProvenanceEvent(
        event_id="prov.local.execution.artifact_registered",
        kind=ProvenanceEventKind.ARTIFACT_REGISTERED,
        run_ref=DomainRef(ref_id="run.noop.local.execution", ref_type="run"),
        artifact_refs=[DomainRef(ref_id=receipt.artifact_id, ref_type="artifact")],
    )
    context_refs = [
        DomainRef(
            ref_id="local.execution_readiness.taskcenter.admission.adsorption.001",
            ref_type="task_center_readiness",
        ),
        DomainRef(
            ref_id="vasp-input-preview.adsorption.fixture.receipt",
            ref_type="vasp_input_preview",
        ),
        DomainRef(
            ref_id="runner.admission_preview.task.helper.vasp.alpha.local.noop",
            ref_type="runner_admission",
        ),
        DomainRef(
            ref_id="prov.parser_replay.artifact.fixture.oszicar.minimal",
            ref_type="provenance_event",
        ),
    ]

    packet = build_dry_run_evidence_packet(
        packet_id="packet.local.execution.preview",
        artifact_receipts=[receipt],
        provenance_events=[event],
        summary="Local execution evidence package preview validates context wiring only.",
        context_refs=context_refs,
        context_metadata={
            "task_center_readiness": {
                "admission_state": "admitted",
                "dispatch_approval_state": "not_dispatch_approved",
            },
            "runner_admission": {
                "admission_state": "admitted_for_noop_receipt_only",
                "dispatch_permitted": False,
            },
            "boundary_flags": {
                "persistent_writes": False,
                "runner_submit_performed": False,
                "claim_release": "draft_only",
            },
        },
    )

    assert packet.context_refs == context_refs
    assert packet.context_metadata["boundary_flags"] == {
        "persistent_writes": False,
        "runner_submit_performed": False,
        "claim_release": "draft_only",
    }
    assert packet.evidence_record.metadata["context_refs"] == [
        {
            "id": "local.execution_readiness.taskcenter.admission.adsorption.001",
            "type": "task_center_readiness",
        },
        {
            "id": "vasp-input-preview.adsorption.fixture.receipt",
            "type": "vasp_input_preview",
        },
        {
            "id": "runner.admission_preview.task.helper.vasp.alpha.local.noop",
            "type": "runner_admission",
        },
        {
            "id": "prov.parser_replay.artifact.fixture.oszicar.minimal",
            "type": "provenance_event",
        },
    ]
    assert packet.evidence_record.metadata["boundary_flags"]["persistent_writes"] is False
    assert packet.evidence_record.claim_eligibility == ClaimEligibility.ENGINEERING_VALIDATION
    assert "accepted_claim" not in packet.evidence_record.metadata
