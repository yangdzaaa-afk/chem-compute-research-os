from __future__ import annotations

from typing import cast

from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CanonicalExecutionChain,
    CanonicalExecutionContext,
    ClaimEligibility,
    DomainRef,
    EngineFamily,
    EvidenceLevel,
    EvidenceRecord,
    GateResult,
    GateStatus,
    ParsedResult,
    ParserReceipt,
    ProvenanceEvent,
    ProvenanceEventKind,
    QualificationResult,
    RunHandle,
    Severity,
    bind_parser_execution_chain,
    resolve_parser_execution_context,
)
from pydantic import BaseModel, Field

from chem_compute_gaussian.toolkit import GaussianLogScanner

_GAUSSIAN_LOG_FIXTURE_PARSER_ID = "gaussian.log.fixture_parser.v2"
_GAUSSIAN_LOG_FIXTURE_SCHEMA_VERSION = "gaussian.log.fixture_parser.v2"


class GaussianParsedOutputPackage(BaseModel):
    parsed_result: ParsedResult
    parser_receipt: ParserReceipt
    qualification_result: QualificationResult
    canonical_execution_chain: CanonicalExecutionChain | None = None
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
    canonical_execution_context: CanonicalExecutionContext | None = None,
    run_handle: RunHandle | None = None,
) -> GaussianParsedOutputPackage:
    canonical_execution_context = resolve_parser_execution_context(
        task_id=task_id,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    parsed = _parse_gaussian_log_text(text, source=artifact.uri)
    parsed_result = ParsedResult(
        task_id=task_id,
        parser_id=_GAUSSIAN_LOG_FIXTURE_PARSER_ID,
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
            "schema_version": _GAUSSIAN_LOG_FIXTURE_SCHEMA_VERSION,
            "qualification_ceiling": "engineering_validation",
        },
    )
    evidence = EvidenceRecord(
        evidence_id=f"evidence.{task_id}.gaussian-log.fixture-parse",
        level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
        artifact_refs=[DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")],
        artifact_roles=cast("list[ArtifactRole]", [artifact.role]),
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        gate_statuses=[gate.status],
        provenance_event_refs=[DomainRef(ref_id=provenance.event_id, ref_type="provenance_event")],
        extraction_method="chem_compute_gaussian.toolkit.GaussianLogScanner",
        confidence="fixture_replay",
        summary="Gaussian log fixture parsed into engineering-only structured data.",
        limitations=[
            "parser replay is not authorized real compute evidence",
            "normal termination does not prove scientific readiness",
        ],
        metadata={
            "parser_id": parsed_result.parser_id,
            "schema_version": _GAUSSIAN_LOG_FIXTURE_SCHEMA_VERSION,
            "normal_termination": bool(parsed.get("normal_termination")),
            "termination_status": parsed.get("termination_status"),
            "failure_class": parsed.get("failure_class"),
            "frequency_count": parsed.get("frequency_count"),
            "imaginary_frequency_count": parsed.get("imaginary_frequency_count"),
            "thermochemistry_available": parsed.get("thermochemistry_available"),
            "parser_blockers": list(gate.blockers),
        },
    )
    parser_receipt = ParserReceipt.from_parsed_result(
        engine=EngineFamily.GAUSSIAN,
        parsed_result=parsed_result,
        canonical_execution_context=canonical_execution_context,
        artifact_refs=[DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")],
        evidence_ref=evidence.ref(),
        source_artifacts=[artifact],
        gate_ref=DomainRef(ref_id=gate.gate_id, ref_type="gate_result"),
        provenance_ref=DomainRef(ref_id=provenance.event_id, ref_type="provenance_event"),
        evidence_level=evidence.level,
        claim_eligibility_ceiling=evidence.claim_eligibility,
        status=gate.status,
        limitations=evidence.limitations,
    )
    qualification_result = QualificationResult.issue(
        parser_receipt=parser_receipt,
        qualification_gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        evidence_ref=evidence.ref(),
        evidence_level=evidence.level,
        claim_eligibility_ceiling=evidence.claim_eligibility,
        status=gate.status,
        limitations=[*evidence.limitations, "scientific qualification was not performed"],
    )
    canonical_execution_chain = bind_parser_execution_chain(
        task_id=task_id,
        parser_receipt=parser_receipt,
        qualification_result=qualification_result,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    return GaussianParsedOutputPackage(
        parsed_result=parsed_result,
        parser_receipt=parser_receipt,
        qualification_result=qualification_result,
        canonical_execution_chain=canonical_execution_chain,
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
    if data.get("failure_class") not in {None, "none"}:
        blockers.append(f"gaussian_failure_marker:{data['failure_class']}")
    if data.get("invalid_frequency_count"):
        blockers.append("frequency_values_invalid_or_nonfinite")
    if data.get("last_scf_energy_hartree") is None:
        blockers.append("scf_energy_missing")
    if not data.get("route_metadata", {}).get("route_line"):
        blockers.append("gaussian_route_metadata_missing")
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
            [] if status == GateStatus.PASS else ["inspect Gaussian log fixture before analysis"]
        ),
    )


def _parse_gaussian_log_text(text: str, *, source: str | None = None) -> dict[str, object]:
    scanner = GaussianLogScanner(source=source, all_frequencies=True)
    scanner.consume(text)
    parsed = scanner.result()
    return {
        **parsed,
        "schema_version": _GAUSSIAN_LOG_FIXTURE_SCHEMA_VERSION,
        "termination_status": _termination_status(
            normal_termination=parsed["normal_termination"],
            error_termination=parsed["error_termination"],
        ),
    }


def _termination_status(
    *,
    normal_termination: bool,
    error_termination: bool,
) -> str:
    if error_termination:
        return "error"
    if normal_termination:
        return "normal"
    return "incomplete"
