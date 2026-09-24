from __future__ import annotations

import re

from chem_compute_core.contracts import (
    ArtifactReceipt,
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
    resolve_parser_execution_context,
)
from pydantic import BaseModel, Field

from chem_compute_gaussian.toolkit import parse_gaussian_text

_GAUSSIAN_LOG_FIXTURE_PARSER_ID = "gaussian.log.fixture_parser.v1"
_GAUSSIAN_LOG_FIXTURE_SCHEMA_VERSION = "gaussian.log.fixture_parser.v1"
_NUMBER_PATTERN = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?"


class GaussianParsedOutputPackage(BaseModel):
    parsed_result: ParsedResult
    parser_receipt: ParserReceipt
    qualification_result: QualificationResult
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
    parsed = parse_gaussian_text(text, source=artifact.uri)
    parsed.update(_parse_gaussian_log_text(text, source=artifact.uri))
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
        artifact_roles=[artifact.role],
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        gate_statuses=[gate.status],
        provenance_event_refs=[DomainRef(ref_id=provenance.event_id, ref_type="provenance_event")],
        extraction_method="chem_compute_gaussian.toolkit.parse_gaussian_text",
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
    return GaussianParsedOutputPackage(
        parsed_result=parsed_result,
        parser_receipt=parser_receipt,
        qualification_result=qualification_result,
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
    lower = text.lower()
    frequencies = _parse_frequency_values(text)
    thermochemistry = _parse_thermochemistry(text)
    normal_termination = "normal termination of gaussian" in lower
    error_termination = "error termination" in lower
    return {
        "schema_version": _GAUSSIAN_LOG_FIXTURE_SCHEMA_VERSION,
        "source": source,
        "normal_termination": normal_termination,
        "error_termination": error_termination,
        "termination_status": _termination_status(
            normal_termination=normal_termination,
            error_termination=error_termination,
        ),
        "route_metadata": _parse_route_metadata(text),
        "frequency_count": len(frequencies),
        "frequencies_cm1": frequencies,
        "imaginary_frequency_count": sum(1 for value in frequencies if value < 0),
        "thermochemistry": thermochemistry,
        "thermochemistry_available": any(value is not None for value in thermochemistry.values()),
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


def _parse_route_metadata(text: str) -> dict[str, object]:
    route_lines = [line.strip() for line in text.splitlines() if line.strip().startswith("#")]
    route_line = " ".join(route_lines)
    tokens = route_line.lstrip("#").strip().split()
    if tokens and tokens[0].lower() in {"p", "n", "t"}:
        tokens = tokens[1:]
    method = None
    basis = None
    job_keywords: list[str] = []
    if tokens:
        method_basis = tokens[0]
        if "/" in method_basis:
            method, basis = method_basis.split("/", 1)
            job_keywords = tokens[1:]
        else:
            job_keywords = tokens
    return {
        "route_line": route_line,
        "method": method,
        "basis": basis,
        "job_keywords": job_keywords,
    }


def _parse_frequency_values(text: str) -> list[float]:
    frequencies: list[float] = []
    for line in text.splitlines():
        if "Frequencies --" in line:
            frequencies.extend(float(item) for item in re.findall(_NUMBER_PATTERN, line))
    return frequencies


def _parse_thermochemistry(text: str) -> dict[str, float | None]:
    patterns = {
        "zero_point_correction_hartree": r"Zero-point correction",
        "thermal_correction_energy_hartree": r"Thermal correction to Energy",
        "thermal_correction_enthalpy_hartree": r"Thermal correction to Enthalpy",
        "thermal_correction_gibbs_hartree": r"Thermal correction to Gibbs Free Energy",
        "sum_electronic_zero_point_hartree": r"Sum of electronic and zero-point Energies",
        "sum_electronic_thermal_energy_hartree": r"Sum of electronic and thermal Energies",
        "sum_electronic_thermal_enthalpy_hartree": r"Sum of electronic and thermal Enthalpies",
        "sum_electronic_thermal_gibbs_hartree": r"Sum of electronic and thermal Free Energies",
    }
    values: dict[str, float | None] = {}
    for field_name, label in patterns.items():
        match = re.search(rf"{label}\s*=\s*({_NUMBER_PATTERN})", text, re.I)
        values[field_name] = float(match.group(1)) if match else None
    return values
