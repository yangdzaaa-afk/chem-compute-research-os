from __future__ import annotations

import json
from pathlib import Path

import pytest
from chem_compute_core.artifact_provenance import (
    ArtifactProvenanceAuditStatus,
    ArtifactReceiptCreate,
    ArtifactReceiptModel,
    audit_artifact_provenance_contracts,
    build_artifact_receipt,
)
from chem_compute_core.provenance_events import (
    ProvenanceEventCreate,
    ProvenanceEventModel,
    build_provenance_event,
)
from pydantic import ValidationError

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "core" / "artifact_provenance_minimal.json"
)

FORBIDDEN_OUTPUT_FIELDS = {
    "run_handle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}


def _fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_fixture_constructs_artifact_receipt_and_provenance_event_without_forbidden_outputs() -> (
    None
):
    payload = _fixture()

    artifact_receipt = build_artifact_receipt(ArtifactReceiptCreate(**payload["artifact_receipt"]))
    provenance_event = build_provenance_event(ProvenanceEventCreate(**payload["provenance_event"]))

    assert isinstance(artifact_receipt, ArtifactReceiptModel)
    assert artifact_receipt.artifact_receipt_id == ("artifact.receipt.input-preview.001")
    assert artifact_receipt.uri == "memory://fixture/vasp-input-preview.json"
    assert artifact_receipt.sha256 == (
        "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    )
    assert artifact_receipt.artifact_role == "input_bundle"
    assert artifact_receipt.producer_ref == "task_node.vasp.input_preview"
    assert artifact_receipt.qualification_ceiling == "dry_run"

    assert isinstance(provenance_event, ProvenanceEventModel)
    assert provenance_event.provenance_event_id == ("provenance.event.input-preview.001")
    assert provenance_event.event_type == "artifact_registered"
    assert provenance_event.subject_ref == "task_node.vasp.input_preview"
    assert provenance_event.output_refs == [artifact_receipt.artifact_receipt_id]
    assert provenance_event.evidence_level == "dry_run"
    assert provenance_event.state_after == "artifact_registered"

    for model_payload in [
        artifact_receipt.model_dump(),
        provenance_event.model_dump(),
    ]:
        assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(model_payload)


def test_artifact_receipt_rejects_invalid_sha256() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError, match="sha256"):
        ArtifactReceiptCreate(**(payload["artifact_receipt"] | {"sha256": "not-a-sha256"}))


def test_provenance_event_rejects_unknown_evidence_level() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError):
        ProvenanceEventCreate(**(payload["provenance_event"] | {"evidence_level": "accepted"}))


def test_provenance_event_requires_output_refs() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError, match="output_refs"):
        ProvenanceEventCreate(**(payload["provenance_event"] | {"output_refs": []}))


def test_artifact_and_event_reject_final_or_accepted_qualification_ceiling() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError, match="qualification_ceiling"):
        ArtifactReceiptCreate(
            **(payload["artifact_receipt"] | {"qualification_ceiling": "accepted"})
        )
    with pytest.raises(ValidationError, match="evidence_level"):
        ProvenanceEventCreate(**(payload["provenance_event"] | {"evidence_level": "final"}))


def test_artifact_provenance_contract_audit_identifies_required_fields_and_gaps() -> None:
    audit = {finding.coverage_area: finding for finding in audit_artifact_provenance_contracts()}

    assert set(audit) == {
        "artifact_identity",
        "content_hash",
        "lineage_links",
        "evidence_level",
        "evidence_package_fields",
    }
    assert audit["artifact_identity"].status == ArtifactProvenanceAuditStatus.IMPLEMENTED
    assert "ArtifactReceipt.artifact_id" in audit["artifact_identity"].implemented_refs
    assert "ArtifactReceiptCreate.artifact_receipt_id" in audit["artifact_identity"].implemented_refs

    assert audit["content_hash"].status == ArtifactProvenanceAuditStatus.IMPLEMENTED
    assert "ArtifactReceipt.sha256" in audit["content_hash"].implemented_refs
    assert "ArtifactReceiptCreate.sha256" in audit["content_hash"].implemented_refs

    assert audit["lineage_links"].status == ArtifactProvenanceAuditStatus.PARTIAL
    assert "ProvenanceEvent.parent_event_refs" in audit["lineage_links"].implemented_refs
    assert "ArtifactReference.producing_node_ref" in audit["lineage_links"].missing_refs

    assert audit["evidence_level"].status == ArtifactProvenanceAuditStatus.IMPLEMENTED
    assert "EvidenceRecord.level" in audit["evidence_level"].implemented_refs
    assert "ProvenanceEventCreate.evidence_level" in audit["evidence_level"].implemented_refs

    assert audit["evidence_package_fields"].status == ArtifactProvenanceAuditStatus.PARTIAL
    assert set(audit["evidence_package_fields"].missing_refs) == {
        "EvidencePackage.parsed_result_refs",
        "EvidencePackage.analysis_result_refs",
        "EvidencePackage.reference_state_ref",
        "EvidencePackage.source_quality_refs",
    }
