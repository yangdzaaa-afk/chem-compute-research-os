from __future__ import annotations

from typing import Final

from chem_compute_core.contracts import ELIGIBILITY_RANK, ClaimEligibility
from pydantic import BaseModel, ConfigDict, Field, model_validator

_FORBIDDEN_EVIDENCE_BINDING_OUTPUTS: Final = [
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
    "claim_release",
]


class ResearchDecisionEvidenceBindingCreate(BaseModel):
    model_config = ConfigDict(frozen=True)

    binding_id: str = Field(min_length=1)
    research_decision_package_ref: str = Field(min_length=1)
    source_route_refs: list[str] = Field(min_length=1)
    captured_source_refs: list[str] = Field(min_length=1)
    decision_source_refs: list[str] = Field(min_length=1)
    evidence_package_refs: list[str] = Field(min_length=1)
    evidence_record_refs: list[str] = Field(min_length=1)
    claim_qualification_ref: str = Field(min_length=1)
    qualification_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    no_claim_release: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_EVIDENCE_BINDING_OUTPUTS)
    )

    @model_validator(mode="after")
    def validate_decision_evidence_binding(self) -> ResearchDecisionEvidenceBindingCreate:
        uncaptured_source_refs = sorted(
            set(self.decision_source_refs) - set(self.captured_source_refs)
        )
        if uncaptured_source_refs:
            raise ValueError(
                "uncaptured source refs: " + ", ".join(uncaptured_source_refs)
            )
        if (
            ELIGIBILITY_RANK[self.qualification_ceiling]
            > ELIGIBILITY_RANK[ClaimEligibility.INTERNAL_REVIEW]
        ):
            raise ValueError("qualification_ceiling cannot exceed internal review")
        if not self.no_claim_release:
            raise ValueError("research decision evidence binding cannot release claims")
        return self


class ResearchDecisionEvidenceBindingModel(ResearchDecisionEvidenceBindingCreate):
    pass


def build_research_decision_evidence_binding(
    request: ResearchDecisionEvidenceBindingCreate,
) -> ResearchDecisionEvidenceBindingModel:
    return ResearchDecisionEvidenceBindingModel(**request.model_dump())


__all__ = [
    "ResearchDecisionEvidenceBindingCreate",
    "ResearchDecisionEvidenceBindingModel",
    "build_research_decision_evidence_binding",
]
