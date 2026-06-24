from __future__ import annotations

import json
from pathlib import Path

import pytest
from chem_compute_knowledge.claim_service import ClaimDraftRequest, build_draft_claim
from chem_compute_knowledge.evidence_service import (
    EvidenceRecordCreate,
    build_evidence_record,
)
from pydantic import ValidationError

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "knowledge" / "evidence_claim_minimal.json"
)

FORBIDDEN_OUTPUT_FIELDS = {
    "RunHandle",
    "run_handle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
    "release_state",
    "claim_release",
}


def _fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_fixture_constructs_evidence_and_draft_claim_without_forbidden_outputs() -> None:
    payload = _fixture()

    evidence = build_evidence_record(EvidenceRecordCreate(**payload["evidence_record"]))
    claim = build_draft_claim(ClaimDraftRequest(**payload["draft_claim"]))

    assert evidence.evidence_record_id == "evidence.fixture.adsorption.preview.001"
    assert evidence.evidence_level == "fixture"
    assert evidence.source_ref == "artifact.receipt.vasp.preview.001"
    assert evidence.artifact_receipt_refs == ["artifact.receipt.vasp.preview.001"]
    assert evidence.provenance_event_refs == ["provenance.event.vasp.preview.001"]
    assert evidence.claim_eligibility == "engineering_validation"
    assert claim.claim_id == "claim.fixture.adsorption.preview.001"
    assert claim.claim_state == "draft"
    assert claim.evidence_record_refs == [evidence.evidence_record_id]
    assert claim.qualification_ceiling == "engineering_validation"
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(evidence.model_dump())
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(claim.model_dump())


def test_evidence_rejects_unknown_evidence_level_and_claim_eligibility() -> None:
    payload = _fixture()["evidence_record"]

    with pytest.raises(ValidationError):
        EvidenceRecordCreate(**(payload | {"evidence_level": "live_cluster_result"}))
    with pytest.raises(ValidationError):
        EvidenceRecordCreate(**(payload | {"claim_eligibility": "final_success"}))


def test_evidence_claim_eligibility_cannot_exceed_evidence_level_ceiling() -> None:
    payload = _fixture()["evidence_record"]

    with pytest.raises(ValidationError, match="cannot support"):
        EvidenceRecordCreate(**(payload | {"claim_eligibility": "accepted_claim"}))


def test_draft_claim_requires_evidence_refs_and_draft_state() -> None:
    payload = _fixture()["draft_claim"]

    with pytest.raises(ValidationError):
        ClaimDraftRequest(**(payload | {"evidence_record_refs": []}))
    with pytest.raises(ValidationError):
        ClaimDraftRequest(**(payload | {"claim_state": "accepted"}))


def test_draft_claim_qualification_ceiling_cannot_exceed_proposal_support() -> None:
    payload = _fixture()["draft_claim"]

    with pytest.raises(ValidationError, match="qualification_ceiling"):
        ClaimDraftRequest(**(payload | {"qualification_ceiling": "external_release"}))
