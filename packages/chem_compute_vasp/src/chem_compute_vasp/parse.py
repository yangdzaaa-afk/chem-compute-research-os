from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ElementTree

from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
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

from chem_compute_vasp.fixture_replay import replay_oszicar_fixture

_NUMBER_PATTERN = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?"
_FLOAT_PATTERN = re.compile(_NUMBER_PATTERN)
_TOTEN_PATTERN = re.compile(rf"free\s+energy\s+TOTEN\s*=\s*({_NUMBER_PATTERN})", re.I)
_VASP_OUTPUT_FIXTURE_PARSER_ID = "vasp.output.fixture_replay.v1"
_VASP_OUTPUT_FIXTURE_SCHEMA_VERSION = "vasp.output.fixture_replay.v1"


class VaspOutputFixtureBundleRequest(BaseModel):
    task_id: str = Field(min_length=1)
    outcar_artifact: ArtifactReceipt
    outcar_text: str
    vasprun_artifact: ArtifactReceipt
    vasprun_text: str
    contcar_artifact: ArtifactReceipt
    contcar_text: str


class VaspParsedOutputPackage(BaseModel):
    parsed_result: ParsedResult
    parser_receipt: ParserReceipt
    qualification_result: QualificationResult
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
    canonical_execution_context: CanonicalExecutionContext | None = None,
    run_handle: RunHandle | None = None,
) -> VaspParsedOutputPackage:
    canonical_execution_context = resolve_parser_execution_context(
        task_id=task_id,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    replay = replay_oszicar_fixture(task_id=task_id, artifact=artifact, text=text)
    artifact_ref = DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")
    parser_receipt = ParserReceipt.from_parsed_result(
        engine=EngineFamily.VASP,
        parsed_result=replay.parsed_result,
        canonical_execution_context=canonical_execution_context,
        artifact_refs=[artifact_ref],
        evidence_ref=replay.evidence_record.ref(),
        gate_ref=DomainRef(ref_id=replay.gate_result.gate_id, ref_type="gate_result"),
        provenance_ref=DomainRef(
            ref_id=replay.provenance_event.event_id,
            ref_type="provenance_event",
        ),
        evidence_level=replay.evidence_record.level,
        claim_eligibility_ceiling=replay.evidence_record.claim_eligibility,
        status=replay.gate_result.status,
        limitations=replay.evidence_record.limitations,
    )
    return VaspParsedOutputPackage(
        parsed_result=replay.parsed_result,
        parser_receipt=parser_receipt,
        qualification_result=QualificationResult.issue(
            parser_receipt=parser_receipt,
            qualification_gate_refs=[
                DomainRef(ref_id=replay.gate_result.gate_id, ref_type="gate_result")
            ],
            evidence_ref=replay.evidence_record.ref(),
            evidence_level=replay.evidence_record.level,
            claim_eligibility_ceiling=replay.evidence_record.claim_eligibility,
            status=replay.gate_result.status,
            limitations=[
                *replay.evidence_record.limitations,
                "scientific qualification was not performed",
            ],
        ),
        parser_quality_gate=replay.gate_result,
        provenance_event=replay.provenance_event,
        evidence_record=replay.evidence_record,
    )


def parse_vasp_output_fixture_bundle(
    request: VaspOutputFixtureBundleRequest,
    *,
    canonical_execution_context: CanonicalExecutionContext | None = None,
    run_handle: RunHandle | None = None,
) -> VaspParsedOutputPackage:
    canonical_execution_context = resolve_parser_execution_context(
        task_id=request.task_id,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    outcar = _parse_outcar_text(request.outcar_text)
    vasprun = _parse_vasprun_text(request.vasprun_text)
    contcar = _parse_contcar_text(request.contcar_text)
    blockers = _parser_blockers(outcar=outcar, vasprun=vasprun, contcar=contcar)
    artifact_receipts = [
        request.outcar_artifact,
        request.vasprun_artifact,
        request.contcar_artifact,
    ]
    artifact_refs = [artifact.artifact_id for artifact in artifact_receipts]
    evidence_id = f"evidence.vasp.output-fixture.{request.task_id}"
    gate = GateResult(
        gate_id=f"vasp.output_fixture.parser_quality.{request.task_id}",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "VASP output fixture bundle parsed energy, force, convergence, and structure summaries."
            if not blockers
            else "VASP output fixture bundle is incomplete or malformed."
        ),
        evidence_refs=[evidence_id],
        blockers=blockers,
        recommendations=[] if not blockers else ["inspect the listed VASP output fixture gaps"],
    )
    provenance = ProvenanceEvent(
        event_id=f"prov.vasp.output-fixture.{request.task_id}",
        kind=ProvenanceEventKind.RESULT_PARSED,
        artifact_refs=[
            DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")
            for artifact in artifact_receipts
        ],
        metadata={
            "parser_id": _VASP_OUTPUT_FIXTURE_PARSER_ID,
            "fixture_replay": True,
            "schema_version": _VASP_OUTPUT_FIXTURE_SCHEMA_VERSION,
            "artifact_roles": [artifact.role for artifact in artifact_receipts],
        },
    )
    parsed_result = ParsedResult(
        task_id=request.task_id,
        parser_id=_VASP_OUTPUT_FIXTURE_PARSER_ID,
        data={
            "schema_version": _VASP_OUTPUT_FIXTURE_SCHEMA_VERSION,
            "outcar_summary": outcar,
            "vasprun_summary": vasprun,
            "contcar_summary": contcar,
            "energy_summary": {
                "outcar_toten_ev": outcar["total_energy_ev"],
                "vasprun_e0_energy_ev": vasprun["total_energy_ev"],
                "selected_total_energy_ev": outcar["total_energy_ev"]
                if outcar["total_energy_ev"] is not None
                else vasprun["total_energy_ev"],
            },
            "force_summary": {
                "outcar_max_force_ev_per_ang": outcar["max_force_ev_per_ang"],
                "vasprun_max_force_ev_per_ang": vasprun["max_force_ev_per_ang"],
                "selected_max_force_ev_per_ang": outcar["max_force_ev_per_ang"]
                if outcar["max_force_ev_per_ang"] is not None
                else vasprun["max_force_ev_per_ang"],
            },
            "convergence_summary": {
                "outcar_completed": outcar["completed"],
                "reached_required_accuracy": outcar["reached_required_accuracy"],
                "nelm_reached": outcar["nelm_reached"],
                "ionic_converged": (
                    outcar["completed"]
                    and outcar["reached_required_accuracy"]
                    and not outcar["nelm_reached"]
                ),
            },
        },
        artifact_refs=artifact_refs,
    )
    evidence = EvidenceRecord(
        evidence_id=evidence_id,
        level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
        artifact_refs=[
            DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")
            for artifact in artifact_receipts
        ],
        artifact_roles=[ArtifactRole(artifact.role) for artifact in artifact_receipts],
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        gate_statuses=[gate.status],
        provenance_event_refs=[DomainRef(ref_id=provenance.event_id, ref_type="provenance_event")],
        extraction_method=_VASP_OUTPUT_FIXTURE_PARSER_ID,
        summary="VASP output fixture replay bound parsed output summaries to source artifacts.",
        limitations=[
            "fixture parsing cannot prove collected artifact integrity or actual VASP execution",
            "fixture parsing cannot support accepted scientific claims",
        ],
        metadata={
            "parser_id": _VASP_OUTPUT_FIXTURE_PARSER_ID,
            "fixture_replay": True,
            "schema_version": _VASP_OUTPUT_FIXTURE_SCHEMA_VERSION,
            "parser_blockers": blockers,
        },
    )
    parser_receipt = ParserReceipt.from_parsed_result(
        engine=EngineFamily.VASP,
        parsed_result=parsed_result,
        canonical_execution_context=canonical_execution_context,
        artifact_refs=[
            DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")
            for artifact in artifact_receipts
        ],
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
    return VaspParsedOutputPackage(
        parsed_result=parsed_result,
        parser_receipt=parser_receipt,
        qualification_result=qualification_result,
        parser_quality_gate=gate,
        provenance_event=provenance,
        evidence_record=evidence,
    )


def _parse_outcar_text(text: str) -> dict[str, object]:
    lower = text.lower()
    forces: list[float] = []
    in_force_table = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if "total-force" in line.lower():
            in_force_table = True
            continue
        if not in_force_table:
            continue
        if "free energy" in line.lower() or "total drift" in line.lower():
            break
        values = [float(value) for value in _FLOAT_PATTERN.findall(line)]
        if len(values) < 6:
            continue
        force_x, force_y, force_z = values[-3:]
        forces.append(math.sqrt(force_x**2 + force_y**2 + force_z**2))
    total_energy_matches = _TOTEN_PATTERN.findall(text)
    version_line = next(
        (line.strip() for line in text.splitlines() if "vasp." in line.lower()),
        None,
    )
    return {
        "completed": (
            "general timing and accounting informations" in lower
            or "voluntary context switches" in lower
        ),
        "reached_required_accuracy": "reached required accuracy" in lower,
        "nelm_reached": "nelm reached" in lower,
        "version_line": version_line,
        "total_energy_ev": float(total_energy_matches[-1]) if total_energy_matches else None,
        "max_force_ev_per_ang": max(forces) if forces else None,
        "force_row_count": len(forces),
    }


def _parse_vasprun_text(text: str) -> dict[str, object]:
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as error:
        return {
            "xml_valid": False,
            "xml_error": str(error),
            "total_energy_ev": None,
            "max_force_ev_per_ang": None,
            "force_row_count": 0,
        }
    calculations = root.findall(".//calculation")
    calculation = calculations[-1] if calculations else root
    energy_values: dict[str, float] = {}
    for node in calculation.findall(".//energy/i"):
        name = node.attrib.get("name")
        if name and node.text:
            try:
                energy_values[name] = float(node.text.strip())
            except ValueError:
                continue
    forces: list[float] = []
    for force_array in calculation.findall(".//varray[@name='forces']"):
        for vector in force_array.findall("v"):
            values = [float(value) for value in _FLOAT_PATTERN.findall(vector.text or "")]
            if len(values) == 3:
                forces.append(math.sqrt(sum(value**2 for value in values)))
    total_energy = energy_values.get("e_0_energy")
    if total_energy is None:
        total_energy = energy_values.get("e_fr_energy")
    return {
        "xml_valid": True,
        "xml_error": None,
        "total_energy_ev": total_energy,
        "max_force_ev_per_ang": max(forces) if forces else None,
        "force_row_count": len(forces),
    }


def _parse_contcar_text(text: str) -> dict[str, object]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    try:
        scale = float(lines[1])
        lattice = [
            [float(value) * scale for value in lines[index].split()] for index in range(2, 5)
        ]
        species = lines[5].split()
        counts = [int(value) for value in lines[6].split()]
        if len(species) != len(counts):
            raise ValueError("species/counts mismatch")
        cursor = 7
        selective_dynamics = lines[cursor].lower().startswith("selective")
        if selective_dynamics:
            cursor += 1
        coordinate_mode = lines[cursor].lower()
        if not coordinate_mode.startswith(("direct", "cartesian")):
            raise ValueError("coordinate mode missing")
        cursor += 1
        atom_count = sum(counts)
        coordinates = lines[cursor : cursor + atom_count]
        if len(coordinates) != atom_count or any(
            len(_FLOAT_PATTERN.findall(line)) < 3 for line in coordinates
        ):
            raise ValueError("coordinate rows incomplete")
    except (IndexError, ValueError) as error:
        return {
            "valid": False,
            "error": str(error),
            "atom_count": 0,
            "species": [],
            "counts": [],
            "selective_dynamics": False,
            "coordinate_mode": None,
            "cell_volume_angstrom3": None,
        }
    return {
        "valid": True,
        "error": None,
        "atom_count": atom_count,
        "species": species,
        "counts": counts,
        "selective_dynamics": selective_dynamics,
        "coordinate_mode": "direct" if coordinate_mode.startswith("direct") else "cartesian",
        "cell_volume_angstrom3": abs(_triple_product(*lattice)),
    }


def _parser_blockers(
    *,
    outcar: dict[str, object],
    vasprun: dict[str, object],
    contcar: dict[str, object],
) -> list[str]:
    blockers: list[str] = []
    if not outcar["completed"]:
        blockers.append("outcar_not_completed")
    if not outcar["reached_required_accuracy"]:
        blockers.append("outcar_required_accuracy_missing")
    if outcar["nelm_reached"]:
        blockers.append("outcar_nelm_reached")
    if outcar["total_energy_ev"] is None:
        blockers.append("outcar_energy_missing")
    if outcar["max_force_ev_per_ang"] is None:
        blockers.append("outcar_force_missing")
    if not vasprun["xml_valid"]:
        blockers.append("vasprun_xml_malformed")
    elif vasprun["total_energy_ev"] is None:
        blockers.append("vasprun_energy_missing")
    elif vasprun["max_force_ev_per_ang"] is None:
        blockers.append("vasprun_force_missing")
    if not contcar["valid"]:
        blockers.append("contcar_structure_incomplete")
    return blockers


def _triple_product(
    first: list[float],
    second: list[float],
    third: list[float],
) -> float:
    return (
        first[0] * (second[1] * third[2] - second[2] * third[1])
        - first[1] * (second[0] * third[2] - second[2] * third[0])
        + first[2] * (second[0] * third[1] - second[1] * third[0])
    )
