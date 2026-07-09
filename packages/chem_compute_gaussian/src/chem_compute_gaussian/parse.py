from __future__ import annotations

from chem_compute_core.contracts import (
    ArtifactReceipt,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    EvidenceRecord,
    GateResult,
    GateStatus,
    ParsedResult,
    ProvenanceEvent,
    ProvenanceEventKind,
    Severity,
)
from pydantic import BaseModel, Field

from chem_compute_gaussian.toolkit import parse_gaussian_text


class GaussianParsedOutputPackage(BaseModel):
    parsed_result: ParsedResult
    parser_quality_gate: GateResult
    provenance_event: ProvenanceEvent
    evidence_record: EvidenceRecord
    claim_eligibility_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    rejected_scientific_claims: list[str] = Field(
        default_factory=lambda: [
            "thermochemistry_final",
            "reaction_profile_final",
            "published_scientific_conclusion",
        ]
    )
    limitations: list[str] = Field(
        default_factory=lambda: [
            "fixture parser replay only",
            "no Gaussian executable or authorized real compute was invoked",
            "parsed data cannot support accepted scientific claims",
        ]
    )


def parse_gaussian_log_fixture(
    *,
    task_id: str,
    artifact: ArtifactReceipt,
    text: str,
) -> GaussianParsedOutputPackage:
    parsed = parse_gaussian_text(text, source=artifact.uri)
    parsed_result = ParsedResult(
        task_id=task_id,
        parser_id="gaussian.log.fixture_parser.v1",
        data=parsed,
        artifact_refs=[artifact.artifact_id],
    )
    gate = _parser_quality_gate(parsed_result, artifact)
    provenance = ProvenanceEvent(
        event_id=f"provenance.{task_id}.gaussian-log.fixture-parse",
        kind=ProvenanceEventKind.RESULT_PARSED,
        task_ref=DomainRef(ref_id=task_id, ref_type="calculation_task"),
        artifact_refs=[DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")],
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        metadata={
            "parser_id": parsed_result.parser_id,
            "source": artifact.uri,
            "qualification_ceiling": "engineering_validation",
        },
    )
    evidence = EvidenceRecord(
        evidence_id=f"evidence.{task_id}.gaussian-log.fixture-parse",
        level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
        artifact_refs=[DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")],
        artifact_roles=[artifact.role],
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        gate_statuses=[gate.status],
        provenance_event_refs=[
            DomainRef(ref_id=provenance.event_id, ref_type="provenance_event")
        ],
        extraction_method="chem_compute_gaussian.toolkit.parse_gaussian_text",
        confidence="fixture_replay",
        summary="Gaussian log fixture parsed into engineering-only structured data.",
        limitations=[
            "parser replay is not authorized real compute evidence",
            "normal termination does not prove scientific readiness",
        ],
    )
    return GaussianParsedOutputPackage(
        parsed_result=parsed_result,
        parser_quality_gate=gate,
        provenance_event=provenance,
        evidence_record=evidence,
    )


def _parser_quality_gate(
    parsed_result: ParsedResult,
    artifact: ArtifactReceipt,
) -> GateResult:
    blockers: list[str] = []
    data = parsed_result.data
    if not data.get("normal_termination"):
        blockers.append("gaussian_normal_termination_missing")
    if data.get("last_scf_energy_hartree") is None:
        blockers.append("scf_energy_missing")
    status = GateStatus.PASS if not blockers else GateStatus.BLOCKED
    return GateResult(
        gate_id=f"gaussian.parser_quality.{parsed_result.task_id}",
        status=status,
        severity=Severity.INFO if status == GateStatus.PASS else Severity.HIGH,
        message=(
            "Gaussian log fixture parser extracted normal termination and SCF energy."
            if status == GateStatus.PASS
            else "Gaussian log fixture parser is blocked by missing required markers."
        ),
        evidence_refs=[artifact.artifact_id],
        blockers=blockers,
        recommendations=(
            []
            if status == GateStatus.PASS
            else ["inspect Gaussian log fixture before analysis"]
        ),
    )
