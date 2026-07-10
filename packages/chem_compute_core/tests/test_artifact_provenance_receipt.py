from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.artifact_provenance import (
    ArtifactProvenanceAuditStatus,
    ArtifactReceiptCreate,
    ArtifactReceiptModel,
    ContentAddressedArtifactReferenceCreate,
    ContentAddressedArtifactReferenceModel,
    EvidenceLineageQueryResult,
    EvidencePackageAssemblyModel,
    EvidencePackageAssemblyRequest,
    assemble_evidence_package,
    audit_artifact_provenance_contracts,
    build_artifact_receipt,
    build_content_addressed_artifact_reference,
    query_evidence_lineage,
)
from chem_compute_core.contracts import DomainRef, GateStatus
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

    assert audit["lineage_links"].status == ArtifactProvenanceAuditStatus.IMPLEMENTED
    assert "ProvenanceEvent.parent_event_refs" in audit["lineage_links"].implemented_refs
    assert "ContentAddressedArtifactReferenceModel.producing_node_ref" in (
        audit["lineage_links"].implemented_refs
    )
    assert audit["lineage_links"].missing_refs == ()

    assert audit["evidence_level"].status == ArtifactProvenanceAuditStatus.IMPLEMENTED
    assert "EvidenceRecord.level" in audit["evidence_level"].implemented_refs
    assert "ProvenanceEventCreate.evidence_level" in audit["evidence_level"].implemented_refs

    assert audit["evidence_package_fields"].status == ArtifactProvenanceAuditStatus.IMPLEMENTED
    assert "EvidencePackageAssemblyRequest.parsed_result_refs" in (
        audit["evidence_package_fields"].implemented_refs
    )
    assert "EvidencePackageAssemblyRequest.source_quality_refs" in (
        audit["evidence_package_fields"].implemented_refs
    )
    assert audit["evidence_package_fields"].missing_refs == ()


def test_content_addressed_artifact_reference_records_stable_hash_and_lineage() -> None:
    content = b'{"energy_ev": -1.23}\n'
    digest = sha256(content).hexdigest()

    artifact_ref = build_content_addressed_artifact_reference(
        ContentAddressedArtifactReferenceCreate(
            content=content,
            media_type="application/json",
            logical_role="parsed_result",
            storage_location="memory://fixture/result.json",
            producing_node_ref="task_node.vasp.parse",
            producing_run_ref="run.vasp.fixture",
            expected_sha256=digest,
        )
    )

    assert isinstance(artifact_ref, ContentAddressedArtifactReferenceModel)
    assert artifact_ref.artifact_ref_id == f"artifact.sha256.{digest}"
    assert artifact_ref.sha256 == digest
    assert artifact_ref.byte_size == len(content)
    assert artifact_ref.media_type == "application/json"
    assert artifact_ref.logical_role == "parsed_result"
    assert artifact_ref.storage_location == "memory://fixture/result.json"
    assert artifact_ref.producing_node_ref == "task_node.vasp.parse"
    assert artifact_ref.producing_run_ref == "run.vasp.fixture"


def test_content_addressed_artifact_reference_rejects_tampered_content_and_missing_producer() -> None:
    content = b"original"
    tampered_digest = sha256(b"tampered").hexdigest()

    with pytest.raises(ValueError, match="content hash mismatch"):
        build_content_addressed_artifact_reference(
            ContentAddressedArtifactReferenceCreate(
                content=content,
                media_type="text/plain",
                logical_role="log",
                storage_location="memory://fixture/log.txt",
                producing_node_ref="task_node.vasp.collect",
                expected_sha256=tampered_digest,
            )
        )

    with pytest.raises(ValidationError, match="producing_node_ref"):
        ContentAddressedArtifactReferenceCreate(
            content=content,
            media_type="text/plain",
            logical_role="log",
            storage_location="memory://fixture/log.txt",
            producing_node_ref="",
        )


def test_evidence_package_assembler_links_results_inputs_and_validation_status() -> None:
    request = EvidencePackageAssemblyRequest(
        evidence_package_id="evidence.package.vasp.parse.001",
        input_refs=[
            DomainRef(ref_id="artifact.sha256.input", ref_type="artifact"),
            DomainRef(ref_id="authorization.evidence.ticket.001", ref_type="authorization_receipt"),
        ],
        output_artifact_refs=[
            DomainRef(ref_id="artifact.sha256.output", ref_type="artifact"),
        ],
        parsed_result_refs=[
            DomainRef(ref_id="parsed_result.vasp.oszicar.001", ref_type="parsed_result"),
        ],
        gate_refs=[
            DomainRef(ref_id="gate.vasp.parser.001", ref_type="gate_result"),
        ],
        gate_statuses=[GateStatus.PASS],
        authorization_receipt_refs=[
            DomainRef(ref_id="authorization.evidence.ticket.001", ref_type="authorization_receipt"),
        ],
        limitations=["fixture evidence only"],
    )

    assembly = assemble_evidence_package(request)

    assert isinstance(assembly, EvidencePackageAssemblyModel)
    assert assembly.evidence_package.evidence_package_id == "evidence.package.vasp.parse.001"
    assert assembly.evidence_package.artifact_refs == request.output_artifact_refs
    assert assembly.evidence_package.parsed_result_refs == request.parsed_result_refs
    assert assembly.evidence_package.gate_refs == request.gate_refs
    assert assembly.input_refs == request.input_refs
    assert assembly.gate_statuses == [GateStatus.PASS]
    assert assembly.authorization_receipt_refs == request.authorization_receipt_refs


def test_evidence_package_assembler_rejects_results_without_inputs_or_validation_status() -> None:
    output_artifact_refs = [DomainRef(ref_id="artifact.sha256.output", ref_type="artifact")]
    gate_refs = [DomainRef(ref_id="gate.vasp.parser.001", ref_type="gate_result")]

    with pytest.raises(ValidationError, match="input_refs"):
        EvidencePackageAssemblyRequest(
            evidence_package_id="evidence.package.missing.input",
            input_refs=[],
            output_artifact_refs=output_artifact_refs,
            gate_refs=gate_refs,
            gate_statuses=[GateStatus.PASS],
            limitations=["fixture evidence only"],
        )

    with pytest.raises(ValidationError, match="gate status"):
        EvidencePackageAssemblyRequest(
            evidence_package_id="evidence.package.missing.status",
            input_refs=[DomainRef(ref_id="artifact.sha256.input", ref_type="artifact")],
            output_artifact_refs=output_artifact_refs,
            gate_refs=gate_refs,
            gate_statuses=[],
            limitations=["fixture evidence only"],
        )


def test_evidence_lineage_query_returns_graph_warnings_and_no_side_effects() -> None:
    assembly = assemble_evidence_package(
        EvidencePackageAssemblyRequest(
            evidence_package_id="evidence.package.query.001",
            input_refs=[DomainRef(ref_id="artifact.sha256.input", ref_type="artifact")],
            output_artifact_refs=[
                DomainRef(ref_id="artifact.sha256.output", ref_type="artifact")
            ],
            parsed_result_refs=[
                DomainRef(ref_id="parsed_result.vasp.oszicar.001", ref_type="parsed_result")
            ],
            gate_refs=[DomainRef(ref_id="gate.vasp.parser.001", ref_type="gate_result")],
            gate_statuses=[GateStatus.PASS],
            limitations=["fixture evidence only"],
        )
    )
    before = assembly.model_dump()

    lineage = query_evidence_lineage(assembly)

    assert isinstance(lineage, EvidenceLineageQueryResult)
    assert lineage.read_only is True
    assert lineage.side_effects == ()
    assert assembly.model_dump() == before
    assert ("artifact.sha256.input", "evidence.package.query.001", "input") in lineage.edges
    assert (
        "gate.vasp.parser.001",
        "evidence.package.query.001",
        "validation_status:pass",
    ) in lineage.edges
    assert "missing_authorization_receipt_refs" in lineage.warnings
    assert "missing_reference_state_ref" in lineage.warnings
