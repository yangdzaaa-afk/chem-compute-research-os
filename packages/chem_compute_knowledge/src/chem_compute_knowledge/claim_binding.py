from __future__ import annotations

from typing import Final

from chem_compute_core.contracts import ELIGIBILITY_RANK, ClaimEligibility, ClaimReleaseState
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_knowledge.claim_service import ClaimModel
from chem_compute_knowledge.evidence_service import EvidenceRecordModel

_FORBIDDEN_CLAIM_BINDING_OUTPUTS: Final = [
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
    "claim_release",
]

_REQUIRED_ELIGIBILITY_BY_STATE: Final = {
    ClaimReleaseState.DRAFT: ClaimEligibility.BACKGROUND_ONLY,
    ClaimReleaseState.INTERNAL_REVIEW: ClaimEligibility.INTERNAL_REVIEW,
    ClaimReleaseState.ACCEPTED: ClaimEligibility.ACCEPTED_CLAIM,
    ClaimReleaseState.EXTERNAL_RELEASE: ClaimEligibility.EXTERNAL_RELEASE,
    ClaimReleaseState.REJECTED: ClaimEligibility.BACKGROUND_ONLY,
    ClaimReleaseState.SUPERSEDED: ClaimEligibility.BACKGROUND_ONLY,
    ClaimReleaseState.NEEDS_MORE_EVIDENCE: ClaimEligibility.BACKGROUND_ONLY,
}


class ClaimEvidenceBindingCreate(BaseModel):
    model_config = ConfigDict(frozen=True)

    binding_id: str = Field(min_length=1)
    claim: ClaimModel
    evidence_records: list[EvidenceRecordModel] = Field(min_length=1)
    knowledge_binding_package_refs: list[str] = Field(min_length=1)
    negative_evidence_record_refs: list[str] = Field(default_factory=list)
    rejected_source_refs: list[str] = Field(default_factory=list)
    requested_release_state: ClaimReleaseState = ClaimReleaseState.DRAFT
    no_claim_release: bool = True

    @model_validator(mode="after")
    def validate_claim_evidence_binding(self) -> ClaimEvidenceBindingCreate:
        record_ids = [record.evidence_record_id for record in self.evidence_records]
        duplicate_record_ids = sorted(
            record_id for record_id in set(record_ids) if record_ids.count(record_id) > 1
        )
        if duplicate_record_ids:
            raise ValueError(
                "duplicate evidence record refs: " + ", ".join(duplicate_record_ids)
            )

        record_id_set = set(record_ids)
        unbound_claim_refs = sorted(set(self.claim.evidence_record_refs) - record_id_set)
        if unbound_claim_refs:
            raise ValueError("unbound claim evidence refs: " + ", ".join(unbound_claim_refs))

        unbound_negative_refs = sorted(set(self.negative_evidence_record_refs) - record_id_set)
        if unbound_negative_refs:
            raise ValueError(
                "unbound negative evidence refs: " + ", ".join(unbound_negative_refs)
            )

        if not self.no_claim_release:
            raise ValueError("claim evidence binding cannot release claims")

        return self


class ClaimEvidenceBindingModel(ClaimEvidenceBindingCreate):
    positive_evidence_record_refs: list[str] = Field(min_length=1)
    max_claim_eligibility: ClaimEligibility
    release_eligible: bool
    release_blockers: list[str]
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_CLAIM_BINDING_OUTPUTS)
    )


def build_claim_evidence_binding(
    request: ClaimEvidenceBindingCreate,
) -> ClaimEvidenceBindingModel:
    negative_refs = set(request.negative_evidence_record_refs)
    positive_records = [
        record for record in request.evidence_records if record.evidence_record_id not in negative_refs
    ]
    positive_refs = [record.evidence_record_id for record in positive_records]
    max_claim_eligibility = _bounded_max_claim_eligibility(
        positive_records=positive_records,
        claim_ceiling=request.claim.qualification_ceiling,
    )
    release_blockers = _release_blockers(
        request=request,
        max_claim_eligibility=max_claim_eligibility,
    )

    return ClaimEvidenceBindingModel(
        **request.model_dump(),
        positive_evidence_record_refs=positive_refs,
        max_claim_eligibility=max_claim_eligibility,
        release_eligible=not release_blockers,
        release_blockers=release_blockers,
    )


def _bounded_max_claim_eligibility(
    *,
    positive_records: list[EvidenceRecordModel],
    claim_ceiling: ClaimEligibility,
) -> ClaimEligibility:
    if not positive_records:
        return ClaimEligibility.BACKGROUND_ONLY

    strongest_record_eligibility = max(
        (record.claim_eligibility for record in positive_records),
        key=lambda eligibility: ELIGIBILITY_RANK[eligibility],
    )
    if ELIGIBILITY_RANK[strongest_record_eligibility] > ELIGIBILITY_RANK[claim_ceiling]:
        return claim_ceiling
    return strongest_record_eligibility


def _release_blockers(
    *,
    request: ClaimEvidenceBindingCreate,
    max_claim_eligibility: ClaimEligibility,
) -> list[str]:
    blockers: list[str] = []
    if request.negative_evidence_record_refs or request.rejected_source_refs:
        blockers.append("negative_or_rejected_source_evidence")

    required_eligibility = _REQUIRED_ELIGIBILITY_BY_STATE[request.requested_release_state]
    if ELIGIBILITY_RANK[max_claim_eligibility] < ELIGIBILITY_RANK[required_eligibility]:
        blockers.append("claim_state_exceeds_evidence_eligibility")

    return blockers


__all__ = [
    "ClaimEvidenceBindingCreate",
    "ClaimEvidenceBindingModel",
    "build_claim_evidence_binding",
]
