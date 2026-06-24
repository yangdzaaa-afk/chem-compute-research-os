from __future__ import annotations

from enum import StrEnum

from chem_compute_core.contracts import (
    ELIGIBILITY_RANK,
    ClaimEligibility,
)
from pydantic import BaseModel, Field, field_validator


class ClaimState(StrEnum):
    DRAFT = "draft"
    ENGINEERING_ONLY = "engineering_only"
    INTERNAL_REVIEW = "internal_review"


class ClaimDraftRequest(BaseModel):
    claim_id: str = Field(min_length=1)
    claim_text: str = Field(min_length=1)
    claim_state: ClaimState = ClaimState.DRAFT
    evidence_record_refs: list[str] = Field(min_length=1)
    qualification_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    review_decision_refs: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @field_validator("claim_state")
    @classmethod
    def validate_draft_state(cls, claim_state: ClaimState) -> ClaimState:
        if claim_state != ClaimState.DRAFT:
            raise ValueError("build_draft_claim only creates draft claims")
        return claim_state

    @field_validator("qualification_ceiling")
    @classmethod
    def validate_qualification_ceiling(
        cls, qualification_ceiling: ClaimEligibility
    ) -> ClaimEligibility:
        if (
            ELIGIBILITY_RANK[qualification_ceiling]
            > ELIGIBILITY_RANK[ClaimEligibility.INTERNAL_REVIEW]
        ):
            raise ValueError("qualification_ceiling cannot exceed proposal/internal review support")
        return qualification_ceiling


class ClaimModel(ClaimDraftRequest):
    pass


def build_draft_claim(request: ClaimDraftRequest) -> ClaimModel:
    return ClaimModel(**request.model_dump())
