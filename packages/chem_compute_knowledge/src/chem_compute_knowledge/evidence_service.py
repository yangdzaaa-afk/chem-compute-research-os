from __future__ import annotations

from chem_compute_core.contracts import (
    ELIGIBILITY_RANK,
    EVIDENCE_LEVEL_CEILING,
    ClaimEligibility,
    EvidenceLevel,
)
from pydantic import BaseModel, Field, model_validator


class EvidenceRecordCreate(BaseModel):
    evidence_record_id: str = Field(min_length=1)
    source_ref: str = Field(min_length=1)
    evidence_level: EvidenceLevel
    content_summary: str = Field(min_length=1)
    artifact_receipt_refs: list[str] = Field(default_factory=list)
    provenance_event_refs: list[str] = Field(default_factory=list)
    quality_flags: list[str] = Field(default_factory=list)
    claim_eligibility: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION

    @model_validator(mode="after")
    def enforce_claim_eligibility_ceiling(self) -> EvidenceRecordCreate:
        ceiling = EVIDENCE_LEVEL_CEILING[self.evidence_level]
        if ELIGIBILITY_RANK[self.claim_eligibility] > ELIGIBILITY_RANK[ceiling]:
            raise ValueError(
                f"{self.evidence_level} evidence cannot support {self.claim_eligibility} claims"
            )
        return self


class EvidenceRecordModel(EvidenceRecordCreate):
    pass


def build_evidence_record(request: EvidenceRecordCreate) -> EvidenceRecordModel:
    return EvidenceRecordModel(**request.model_dump())
