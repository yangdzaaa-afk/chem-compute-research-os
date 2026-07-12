from __future__ import annotations

from enum import StrEnum
from typing import Final

from chem_compute_core.contracts import ELIGIBILITY_RANK, ClaimEligibility, EvidenceLevel
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_knowledge.evidence_service import EvidenceRecordModel

_FORBIDDEN_RELEASE_DECISION_OUTPUTS: Final = [
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
    "claim_release",
]

_DECISION_REQUIRED_ELIGIBILITY: Final = {
    "draft": ClaimEligibility.BACKGROUND_ONLY,
    "internal": ClaimEligibility.INTERNAL_REVIEW,
    "publishable": ClaimEligibility.ACCEPTED_CLAIM,
    "rejected": ClaimEligibility.BACKGROUND_ONLY,
    "negative": ClaimEligibility.BACKGROUND_ONLY,
}

_EVIDENCE_LEVEL_RANK: Final = {
    EvidenceLevel.LITERATURE_BACKGROUND: 0,
    EvidenceLevel.FIXTURE: 1,
    EvidenceLevel.DRY_RUN: 2,
    EvidenceLevel.PARSER_REPLAY: 3,
    EvidenceLevel.REMOTE_RECEIPT: 4,
    EvidenceLevel.MODEL_PREDICTION: 5,
    EvidenceLevel.PRIMARY_LITERATURE: 6,
    EvidenceLevel.CURATED_DATASET: 7,
    EvidenceLevel.AUTHORIZED_REAL_COMPUTE: 8,
    EvidenceLevel.REPRODUCED_REAL_COMPUTE: 9,
}


class ReleaseDecisionKind(StrEnum):
    DRAFT = "draft"
    INTERNAL = "internal"
    PUBLISHABLE = "publishable"
    REJECTED = "rejected"
    NEGATIVE = "negative"


class ReleaseDecisionRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    release_decision_id: str = Field(min_length=1)
    target_ref: str = Field(min_length=1)
    evidence_records: list[EvidenceRecordModel] = Field(min_length=1)
    requested_decision: ReleaseDecisionKind = ReleaseDecisionKind.DRAFT
    negative_evidence_record_refs: list[str] = Field(default_factory=list)
    rejected_source_refs: list[str] = Field(default_factory=list)
    no_claim_release: bool = True

    @model_validator(mode="after")
    def validate_release_decision_request(self) -> ReleaseDecisionRequest:
        record_ids = [record.evidence_record_id for record in self.evidence_records]
        duplicate_record_ids = sorted(
            record_id for record_id in set(record_ids) if record_ids.count(record_id) > 1
        )
        if duplicate_record_ids:
            raise ValueError(
                "duplicate evidence record refs: " + ", ".join(duplicate_record_ids)
            )

        record_id_set = set(record_ids)
        unbound_negative_refs = sorted(set(self.negative_evidence_record_refs) - record_id_set)
        if unbound_negative_refs:
            raise ValueError(
                "unbound negative evidence refs: " + ", ".join(unbound_negative_refs)
            )

        if not self.no_claim_release:
            raise ValueError("release decision gate cannot release claims")

        return self


class ReleaseDecisionModel(ReleaseDecisionRequest):
    strongest_evidence_level: EvidenceLevel
    max_claim_eligibility: ClaimEligibility
    decision: ReleaseDecisionKind
    release_eligible: bool
    blockers: list[str]
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RELEASE_DECISION_OUTPUTS)
    )
    claim_release_performed: bool = False


def decide_release_decision(request: ReleaseDecisionRequest) -> ReleaseDecisionModel:
    positive_records = [
        record
        for record in request.evidence_records
        if record.evidence_record_id not in set(request.negative_evidence_record_refs)
    ]
    max_claim_eligibility = _max_claim_eligibility(positive_records)
    strongest_evidence_level = _strongest_evidence_level(request.evidence_records)
    blockers = _release_decision_blockers(
        request=request,
        max_claim_eligibility=max_claim_eligibility,
    )
    decision = _decision_for_request(
        request=request,
        max_claim_eligibility=max_claim_eligibility,
    )
    return ReleaseDecisionModel(
        **request.model_dump(),
        strongest_evidence_level=strongest_evidence_level,
        max_claim_eligibility=max_claim_eligibility,
        decision=decision,
        release_eligible=decision == request.requested_decision and not blockers,
        blockers=blockers,
        claim_release_performed=False,
    )


def _max_claim_eligibility(
    evidence_records: list[EvidenceRecordModel],
) -> ClaimEligibility:
    if not evidence_records:
        return ClaimEligibility.BACKGROUND_ONLY
    return max(
        (record.claim_eligibility for record in evidence_records),
        key=lambda eligibility: ELIGIBILITY_RANK[eligibility],
    )


def _strongest_evidence_level(
    evidence_records: list[EvidenceRecordModel],
) -> EvidenceLevel:
    return max(
        (record.evidence_level for record in evidence_records),
        key=lambda level: _EVIDENCE_LEVEL_RANK[level],
    )


def _release_decision_blockers(
    *,
    request: ReleaseDecisionRequest,
    max_claim_eligibility: ClaimEligibility,
) -> list[str]:
    if request.negative_evidence_record_refs:
        return ["negative_evidence_requires_negative_result"]
    if request.rejected_source_refs:
        return ["rejected_source_requires_rejected_decision"]

    required_eligibility = _DECISION_REQUIRED_ELIGIBILITY[request.requested_decision.value]
    if ELIGIBILITY_RANK[max_claim_eligibility] < ELIGIBILITY_RANK[required_eligibility]:
        return ["claim_state_exceeds_evidence_eligibility"]
    return []


def _decision_for_request(
    *,
    request: ReleaseDecisionRequest,
    max_claim_eligibility: ClaimEligibility,
) -> ReleaseDecisionKind:
    if request.negative_evidence_record_refs:
        return ReleaseDecisionKind.NEGATIVE
    if request.rejected_source_refs or request.requested_decision == ReleaseDecisionKind.REJECTED:
        return ReleaseDecisionKind.REJECTED
    if (
        request.requested_decision == ReleaseDecisionKind.PUBLISHABLE
        and ELIGIBILITY_RANK[max_claim_eligibility]
        >= ELIGIBILITY_RANK[ClaimEligibility.ACCEPTED_CLAIM]
    ):
        return ReleaseDecisionKind.PUBLISHABLE
    if ELIGIBILITY_RANK[max_claim_eligibility] >= ELIGIBILITY_RANK[
        ClaimEligibility.INTERNAL_REVIEW
    ]:
        return ReleaseDecisionKind.INTERNAL
    return ReleaseDecisionKind.DRAFT


__all__ = [
    "ReleaseDecisionKind",
    "ReleaseDecisionModel",
    "ReleaseDecisionRequest",
    "decide_release_decision",
]
