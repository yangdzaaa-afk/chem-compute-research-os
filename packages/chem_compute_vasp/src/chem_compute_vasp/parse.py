from __future__ import annotations

from chem_compute_core.contracts import (
    ArtifactReceipt,
    ClaimEligibility,
    EvidenceRecord,
    GateResult,
    ParsedResult,
    ProvenanceEvent,
)
from pydantic import BaseModel, Field

from chem_compute_vasp.fixture_replay import replay_oszicar_fixture


class VaspParsedOutputPackage(BaseModel):
    parsed_result: ParsedResult
    parser_quality_gate: GateResult
    provenance_event: ProvenanceEvent
    evidence_record: EvidenceRecord
    claim_eligibility_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    rejected_scientific_claims: list[str] = Field(
        default_factory=lambda: [
            "adsorption_energy",
            "relaxed_structure_final",
            "published_scientific_conclusion",
        ]
    )
    limitations: list[str] = Field(
        default_factory=lambda: [
            "fixture parser replay only",
            "no VASP executable or authorized real compute was invoked",
            "parsed data cannot support accepted scientific claims",
        ]
    )


def parse_vasp_oszicar_fixture(
    *,
    task_id: str,
    artifact: ArtifactReceipt,
    text: str,
) -> VaspParsedOutputPackage:
    replay = replay_oszicar_fixture(task_id=task_id, artifact=artifact, text=text)
    return VaspParsedOutputPackage(
        parsed_result=replay.parsed_result,
        parser_quality_gate=replay.gate_result,
        provenance_event=replay.provenance_event,
        evidence_record=replay.evidence_record,
    )
