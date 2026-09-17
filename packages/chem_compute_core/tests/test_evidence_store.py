from __future__ import annotations

import json
from pathlib import Path
from typing import get_type_hints

import pytest
from chem_compute_core.artifact_provenance import (
    EvidencePackageAssemblyRequest,
    assemble_evidence_package,
)
from chem_compute_core.contracts import (
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    GateStatus,
)
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from chem_compute_core import (
    EVIDENCE_STORE_CONTRACT_VERSION,
    EvidencePackageDocument,
    EvidencePackageProjection,
    EvidencePackageReadReceipt,
    EvidencePackageReadRequest,
    EvidencePackageWriteReceipt,
    EvidencePackageWriteRequest,
    EvidenceStore,
    ProvenanceGraphStorageRef,
    canonical_evidence_package_bytes,
    evidence_package_object_key,
    evidence_package_sha256,
    project_evidence_package,
)


def test_evidence_store_contract_is_versioned_round_trip_port() -> None:
    assert EVIDENCE_STORE_CONTRACT_VERSION == "chem_compute_core.evidence_store.v1"
    assert hasattr(EvidenceStore, "write")
    assert hasattr(EvidenceStore, "read")
    assert get_type_hints(EvidenceStore.write) == {
        "request": EvidencePackageWriteRequest,
        "return": EvidencePackageWriteReceipt,
    }
    assert get_type_hints(EvidenceStore.read) == {
        "request": EvidencePackageReadRequest,
        "return": EvidencePackageReadReceipt,
    }


def test_evidence_package_canonical_bytes_are_stable_and_project_read_only() -> None:
    document = _document()
    reordered = _document(reverse=True)

    canonical = canonical_evidence_package_bytes(document)

    assert canonical == canonical_evidence_package_bytes(reordered)
    assert canonical.endswith(b"\n")
    assert evidence_package_sha256(document) == evidence_package_sha256(reordered)
    assert evidence_package_object_key(evidence_package_sha256(document)) == (
        f"evidence/{evidence_package_sha256(document)}.json"
    )

    payload = json.loads(canonical)
    assert payload["assembly"]["evidence_package"]["gate_refs"] == [
        {"ref_id": "gate.evidence.a", "ref_type": "gate_result"},
        {"ref_id": "gate.evidence.z", "ref_type": "gate_result"},
    ]
    assert payload["assembly"]["gate_statuses"] == ["pass", "fail"]

    projection = project_evidence_package(document)

    assert projection.evidence_package_id == "evidence.package.persisted.001"
    assert projection.evidence_level == EvidenceLevel.FIXTURE
    assert projection.claim_eligibility_ceiling == (
        ClaimEligibility.ENGINEERING_VALIDATION
    )
    assert projection.read_only is True
    assert projection.side_effects == ()
    assert projection.claim_release_performed is False
    assert projection.provenance_graph_id == "provenance.graph.evidence.001"
    assert {
        "content",
        "authorization_ticket",
        "claim_release_state",
        "accepted_claim",
    }.isdisjoint(projection.model_dump())


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("missing_logs", "log_refs"),
        ("missing_citations", "citation_refs"),
        ("missing_authorization", "authorization receipt refs"),
        ("malformed_authorization", "authorization receipt ref_id"),
        ("gate_status_mismatch", "gate status count"),
        ("artifact_mismatch", "output artifact refs"),
        ("empty_reference_state", "reference state ref"),
        ("duplicate_citation", "citation refs must be unique"),
    ],
)
def test_evidence_package_document_rejects_incomplete_or_ambiguous_bindings(
    mutation: str,
    message: str,
) -> None:
    payload = _document().model_dump(mode="python")

    if mutation == "missing_logs":
        payload["log_refs"] = []
    elif mutation == "missing_citations":
        payload["citation_refs"] = []
    elif mutation == "missing_authorization":
        payload["assembly"]["authorization_receipt_refs"] = []
    elif mutation == "malformed_authorization":
        payload["assembly"]["authorization_receipt_refs"][0]["ref_id"] = (
            "authorization.receipt.invalid"
        )
    elif mutation == "gate_status_mismatch":
        payload["assembly"]["gate_statuses"] = [GateStatus.PASS]
    elif mutation == "artifact_mismatch":
        payload["assembly"]["output_artifact_refs"][0]["ref_id"] = (
            "artifact.output.mismatched"
        )
    elif mutation == "empty_reference_state":
        payload["assembly"]["evidence_package"]["reference_state_ref"] = {
            "ref_id": "",
            "ref_type": "",
        }
    else:
        payload["citation_refs"] = (
            *payload["citation_refs"],
            payload["citation_refs"][0],
        )

    with pytest.raises(ValidationError, match=message):
        EvidencePackageDocument.model_validate(payload)


def test_evidence_package_revalidates_ceiling_at_serialization_and_projection() -> None:
    document = _document()
    document.assembly.evidence_package.claim_eligibility_ceiling = (
        ClaimEligibility.EXTERNAL_RELEASE
    )

    with pytest.raises(ValidationError, match=r"fixture.*external_release"):
        canonical_evidence_package_bytes(document)
    with pytest.raises(ValidationError, match=r"fixture.*external_release"):
        project_evidence_package(document)


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        (
            {"claim_eligibility_ceiling": ClaimEligibility.EXTERNAL_RELEASE},
            r"fixture.*external_release",
        ),
        ({"side_effects": ("claim.release",)}, "side effects must be empty"),
    ],
)
def test_evidence_package_projection_rejects_escalation_or_side_effects(
    updates: dict[str, object],
    message: str,
) -> None:
    payload = project_evidence_package(_document()).model_dump(mode="python")
    payload.update(updates)

    with pytest.raises(ValidationError, match=message):
        EvidencePackageProjection.model_validate(payload)


def test_evidence_package_schema_tracks_external_serialization_contract() -> None:
    schema_path = (
        Path(__file__).resolve().parents[3]
        / "schemas"
        / "evidence_package_document.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))

    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(_document().model_dump(mode="json"))
    assert schema["$id"] == EVIDENCE_STORE_CONTRACT_VERSION
    assert schema["properties"]["contract_version"]["const"] == (
        EVIDENCE_STORE_CONTRACT_VERSION
    )
    assert set(schema["required"]) == set(EvidencePackageDocument.model_fields)
    assert schema["additionalProperties"] is False


@pytest.mark.parametrize(
    "mutation",
    [
        "missing_logs",
        "missing_authorization",
        "ceiling_escalation",
        "empty_reference_state",
    ],
)
def test_evidence_package_schema_rejects_incomplete_or_escalated_payloads(
    mutation: str,
) -> None:
    schema_path = (
        Path(__file__).resolve().parents[3]
        / "schemas"
        / "evidence_package_document.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    payload = _document().model_dump(mode="json")

    if mutation == "missing_logs":
        payload["log_refs"] = []
    elif mutation == "missing_authorization":
        payload["assembly"]["authorization_receipt_refs"] = []
    elif mutation == "ceiling_escalation":
        payload["assembly"]["evidence_package"][
            "claim_eligibility_ceiling"
        ] = "external_release"
    else:
        payload["assembly"]["evidence_package"]["reference_state_ref"] = {
            "ref_id": "",
            "ref_type": "",
        }

    errors = list(Draft202012Validator(schema).iter_errors(payload))

    assert errors, f"schema accepted invalid evidence package mutation: {mutation}"


def _document(*, reverse: bool = False) -> EvidencePackageDocument:
    input_refs = [
        _ref("artifact.input.a", "artifact"),
        _ref("artifact.input.z", "artifact"),
    ]
    output_refs = [
        _ref("artifact.output.a", "artifact"),
        _ref("artifact.output.z", "artifact"),
    ]
    parsed_refs = [
        _ref("parsed.result.a", "parsed_result"),
        _ref("parsed.result.z", "parsed_result"),
    ]
    analysis_refs = [
        _ref("analysis.result.a", "analysis_result"),
        _ref("analysis.result.z", "analysis_result"),
    ]
    gate_pairs = [
        (_ref("gate.evidence.a", "gate_result"), GateStatus.PASS),
        (_ref("gate.evidence.z", "gate_result"), GateStatus.FAIL),
    ]
    authorization_refs = [
        _ref(
            "authorization.receipt.v1." + "a" * 64,
            "authorization_receipt",
        )
    ]
    source_quality_refs = [
        _ref("source.quality.a", "source_quality"),
        _ref("source.quality.z", "source_quality"),
    ]
    log_refs = [
        _ref("artifact.log.stderr", "artifact"),
        _ref("artifact.log.stdout", "artifact"),
    ]
    citation_refs = [
        _ref("source.record.a", "source_record"),
        _ref("source.record.z", "source_record"),
    ]
    if reverse:
        input_refs.reverse()
        output_refs.reverse()
        parsed_refs.reverse()
        analysis_refs.reverse()
        gate_pairs.reverse()
        source_quality_refs.reverse()
        log_refs.reverse()
        citation_refs.reverse()

    assembly = assemble_evidence_package(
        EvidencePackageAssemblyRequest(
            evidence_package_id="evidence.package.persisted.001",
            input_refs=input_refs,
            output_artifact_refs=output_refs,
            parsed_result_refs=parsed_refs,
            analysis_result_refs=analysis_refs,
            gate_refs=[ref for ref, _ in gate_pairs],
            gate_statuses=[status for _, status in gate_pairs],
            authorization_receipt_refs=authorization_refs,
            reference_state_ref=_ref(
                "reference.state.evidence.001",
                "reference_state",
            ),
            source_quality_refs=source_quality_refs,
            evidence_level=EvidenceLevel.FIXTURE,
            claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
            limitations=["fixture-backed persisted evidence candidate only"],
        )
    )
    return EvidencePackageDocument(
        assembly=assembly,
        log_refs=log_refs,
        citation_refs=citation_refs,
        provenance_graph_ref=_provenance_ref(),
    )


def _provenance_ref() -> ProvenanceGraphStorageRef:
    content_sha256 = "1" * 64
    return ProvenanceGraphStorageRef(
        graph_id="provenance.graph.evidence.001",
        profile_id="artifact.local.evidence",
        namespace_id="mission-evidence",
        object_key=f"provenance/{content_sha256}.json",
        content_sha256=content_sha256,
        manifest_sha256="2" * 64,
    )


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)
