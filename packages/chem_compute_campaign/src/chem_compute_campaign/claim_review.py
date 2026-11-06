from __future__ import annotations

from collections.abc import Mapping

from chem_compute_knowledge import ClaimEvidenceBindingCreate, build_claim_evidence_binding


def build_claim_review_cli_payload(payload: Mapping[str, object]) -> dict[str, object]:
    request = ClaimEvidenceBindingCreate.model_validate(dict(payload))
    reviewed = build_claim_evidence_binding(request)
    return {
        "schema_version": "chem_compute.cli.claim_review.v1",
        "action": "claim.review",
        "status": "reviewed",
        "binding": reviewed.model_dump(mode="json"),
        "claim_ref": reviewed.claim.claim_id,
        "evidence_refs": [record.evidence_record_id for record in reviewed.evidence_records],
        "positive_evidence_record_refs": list(reviewed.positive_evidence_record_refs),
        "negative_result": {
            "negative_result_kind": (
                "negative_or_rejected_source_evidence"
                if reviewed.negative_evidence_record_refs or reviewed.rejected_source_refs
                else "none"
            ),
            "negative_evidence_record_refs": list(reviewed.negative_evidence_record_refs),
            "rejected_source_refs": list(reviewed.rejected_source_refs),
            "release_blockers": list(reviewed.release_blockers),
            "what_is_forbidden_to_claim": [
                "accepted scientific conclusion",
                "claim release",
                "final success",
            ],
        },
        "max_claim_eligibility": reviewed.max_claim_eligibility.value,
        "release_eligible": reviewed.release_eligible,
        "release_blockers": list(reviewed.release_blockers),
        "claim_release_performed": False,
        "scientific_success_claimed": False,
    }
