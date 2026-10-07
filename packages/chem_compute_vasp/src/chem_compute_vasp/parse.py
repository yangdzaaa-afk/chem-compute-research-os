from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ElementTree
from hashlib import sha256
from pathlib import Path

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
_SHA256_PATTERN = r"^[0-9a-fA-F]{64}$"
_VASP_OUTPUT_FIXTURE_PARSER_ID = "vasp.output.fixture_replay.v1"
_VASP_OUTPUT_FIXTURE_SCHEMA_VERSION = "vasp.output.fixture_replay.v1"
_VASP_OUTPUT_REAL_PARSER_ID = "vasp.output.real_directory.v1"
_VASP_OUTPUT_REAL_SCHEMA_VERSION = "vasp.output.real_directory.v1"


class VaspOutputFixtureBundleRequest(BaseModel):
    task_id: str = Field(min_length=1)
    outcar_artifact: ArtifactReceipt
    outcar_text: str
    vasprun_artifact: ArtifactReceipt
    vasprun_text: str
    contcar_artifact: ArtifactReceipt
    contcar_text: str


class VaspRealOutputDirectoryRequest(BaseModel):
    """Read-only description of one collected VASP run directory."""

    task_id: str = Field(min_length=1)
    run_label: str = Field(min_length=1)
    output_directory: str = Field(min_length=1)
    expected_contcar_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    expected_poscar_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    expected_atom_count: int | None = Field(default=None, ge=1)
    execution_evidence_ref: str | None = Field(default=None, min_length=1)


class VaspRealOutputPackage(BaseModel):
    task_id: str
    run_label: str
    output_directory: str
    parsed_result: ParsedResult
    parser_receipt: ParserReceipt | None = None
    parser_quality_gate: GateResult
    provenance_event: ProvenanceEvent
    evidence_record: EvidenceRecord | None = None
    artifact_receipts: list[ArtifactReceipt] = Field(default_factory=list)
    claim_eligibility_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    limitations: list[str] = Field(default_factory=list)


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


def parse_vasp_real_output_directory(
    request: VaspRealOutputDirectoryRequest,
    *,
    canonical_execution_context: CanonicalExecutionContext | None = None,
    run_handle: RunHandle | None = None,
) -> VaspRealOutputPackage:
    """Parse one collected VASP directory without starting or modifying a run.

    The parser deliberately requires an execution-evidence reference and an
    expected final-structure hash before its result can be used by the
    adsorption qualification function.  Reading a directory alone is not
    proof that the files came from an authorized VASP calculation.
    """

    canonical_execution_context = resolve_parser_execution_context(
        task_id=request.task_id,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    root = Path(request.output_directory).expanduser().resolve()
    file_specs = {
        "OUTCAR": ("text/plain", ArtifactRole.RAW_OUTPUT),
        "vasprun.xml": ("application/xml", ArtifactRole.RAW_OUTPUT),
        "CONTCAR": ("text/plain", ArtifactRole.RAW_OUTPUT),
    }
    optional_specs = {
        "POSCAR": ("text/plain", ArtifactRole.RENDERED_INPUT),
    }
    artifacts: list[ArtifactReceipt] = []
    payloads: dict[str, bytes] = {}
    blockers: list[str] = []

    if not root.is_dir():
        blockers.append("output_directory_missing")

    for filename, (media_type, role) in {**file_specs, **optional_specs}.items():
        path = root / filename
        if not path.is_file():
            if filename in file_specs:
                blockers.append(f"missing_{filename.lower().replace('.', '_')}")
            elif filename == "POSCAR" and request.expected_poscar_sha256 is not None:
                blockers.append("missing_poscar_for_expected_hash")
            continue
        content = path.read_bytes()
        payloads[filename] = content
        artifacts.append(
            ArtifactReceipt(
                artifact_id=f"artifact.vasp.real.{request.task_id}.{filename.lower()}",
                uri=path.as_uri(),
                sha256=sha256(content).hexdigest(),
                byte_size=len(content),
                media_type=media_type,
                role=role,
                producing_run_id=request.run_label,
            )
        )

    outcar = _parse_outcar_text(payloads.get("OUTCAR", b"").decode("utf-8", errors="replace"))
    vasprun = _parse_vasprun_text(
        payloads.get("vasprun.xml", b"").decode("utf-8", errors="replace")
    )
    contcar = _parse_contcar_text(
        payloads.get("CONTCAR", b"").decode("utf-8", errors="replace")
    )
    outcar_blockers = _parser_blockers(outcar=outcar, vasprun=vasprun, contcar=contcar)
    blockers.extend(outcar_blockers)
    if (
        outcar["total_energy_ev"] is not None
        and vasprun["total_energy_ev"] is not None
        and not math.isclose(
            float(outcar["total_energy_ev"]),
            float(vasprun["total_energy_ev"]),
            rel_tol=0.0,
            abs_tol=1.0e-4,
        )
    ):
        blockers.append("outcar_vasprun_energy_mismatch")

    structure_hashes = {
        "poscar_sha256": _artifact_sha256(artifacts, "POSCAR"),
        "contcar_sha256": _artifact_sha256(artifacts, "CONTCAR"),
    }
    if request.expected_poscar_sha256 is None:
        blockers.append("poscar_hash_unbound")
    elif structure_hashes["poscar_sha256"] is None:
        blockers.append("poscar_missing")
    if (
        request.expected_poscar_sha256 is not None
        and structure_hashes["poscar_sha256"]
        and structure_hashes["poscar_sha256"] != request.expected_poscar_sha256.lower()
    ):
        blockers.append("poscar_hash_mismatch")
    if (
        request.expected_contcar_sha256 is not None
        and structure_hashes["contcar_sha256"]
        and structure_hashes["contcar_sha256"] != request.expected_contcar_sha256.lower()
    ):
        blockers.append("contcar_hash_mismatch")
    if (
        request.expected_atom_count is not None
        and contcar["valid"]
        and contcar["atom_count"] != request.expected_atom_count
    ):
        blockers.append("contcar_atom_count_mismatch")
    if request.expected_contcar_sha256 is None:
        blockers.append("contcar_hash_unbound")
    if request.expected_atom_count is None:
        blockers.append("expected_atom_count_unbound")
    if request.execution_evidence_ref is None:
        blockers.append("authorized_execution_evidence_required")

    artifact_refs = [artifact.artifact_id for artifact in artifacts]
    evidence_id = f"evidence.vasp.output-real.{request.task_id}"
    gate = GateResult(
        gate_id=f"vasp.output_real.parser_quality.{request.task_id}",
        status=GateStatus.PASS if not blockers else GateStatus.BLOCKED,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "VASP real output directory parsed with file, energy, convergence, and structure checks."
            if not blockers
            else "VASP real output directory is incomplete, unbound, or internally inconsistent."
        ),
        evidence_refs=artifact_refs,
        blockers=list(dict.fromkeys(blockers)),
        recommendations=(
            []
            if not blockers
            else ["resolve every listed output, hash, convergence, and execution-evidence blocker"]
        ),
    )
    provenance = ProvenanceEvent(
        event_id=f"prov.vasp.output-real.{request.task_id}",
        kind=ProvenanceEventKind.RESULT_PARSED,
        task_ref=DomainRef(ref_id=request.task_id, ref_type="calculation_task"),
        artifact_refs=[DomainRef(ref_id=item, ref_type="artifact") for item in artifact_refs],
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        metadata={
            "parser_id": _VASP_OUTPUT_REAL_PARSER_ID,
            "real_output_directory": True,
            "schema_version": _VASP_OUTPUT_REAL_SCHEMA_VERSION,
            "run_label": request.run_label,
            "execution_evidence_ref": request.execution_evidence_ref,
        },
    )
    parsed_result = ParsedResult(
        task_id=request.task_id,
        parser_id=_VASP_OUTPUT_REAL_PARSER_ID,
        data={
            "schema_version": _VASP_OUTPUT_REAL_SCHEMA_VERSION,
            "run_label": request.run_label,
            "output_source": "real_directory",
            "file_manifest": {
                artifact.uri.rsplit("/", 1)[-1]: {
                    "sha256": artifact.sha256,
                    "byte_size": artifact.byte_size,
                    "role": str(artifact.role),
                }
                for artifact in artifacts
            },
            "outcar_summary": outcar,
            "vasprun_summary": vasprun,
            "contcar_summary": contcar,
            "structure_hashes": structure_hashes,
            "expected_contcar_sha256": request.expected_contcar_sha256,
            "expected_poscar_sha256": request.expected_poscar_sha256,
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
            "parser_blockers": list(dict.fromkeys(blockers)),
        },
        artifact_refs=artifact_refs,
    )
    evidence_level = EvidenceLevel.REMOTE_RECEIPT
    claim_ceiling = ClaimEligibility.ENGINEERING_VALIDATION
    limitations = [
        "directory bytes were read; the parser does not authenticate the VASP process or collection chain",
        "scientific qualification remains separate from parser success",
        "publication_ready remains false until the three-run adsorption gate and product review pass",
    ]
    evidence = (
        EvidenceRecord(
            evidence_id=evidence_id,
            level=evidence_level,
            claim_eligibility=claim_ceiling,
            artifact_refs=[DomainRef(ref_id=item, ref_type="artifact") for item in artifact_refs],
            artifact_roles=[artifact.role for artifact in artifacts],
            gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
            gate_statuses=[gate.status],
            provenance_event_refs=[DomainRef(ref_id=provenance.event_id, ref_type="provenance_event")],
            extraction_method=_VASP_OUTPUT_REAL_PARSER_ID,
            confidence="bounded_file_and_hash_readback",
            summary="Collected VASP output bytes were parsed and bound to file hashes and a parser gate.",
            limitations=limitations,
            metadata={
                "parser_id": _VASP_OUTPUT_REAL_PARSER_ID,
                "filesystem_output_directory": True,
                "execution_evidence_ref": request.execution_evidence_ref,
                "parser_blockers": list(dict.fromkeys(blockers)),
            },
        )
        if artifact_refs
        else None
    )
    parser_receipt = (
        ParserReceipt.from_parsed_result(
            engine=EngineFamily.VASP,
            parsed_result=parsed_result,
            canonical_execution_context=canonical_execution_context,
            artifact_refs=[DomainRef(ref_id=item, ref_type="artifact") for item in artifact_refs],
            evidence_ref=evidence.ref(),
            gate_ref=DomainRef(ref_id=gate.gate_id, ref_type="gate_result"),
            provenance_ref=DomainRef(ref_id=provenance.event_id, ref_type="provenance_event"),
            evidence_level=evidence_level,
            claim_eligibility_ceiling=claim_ceiling,
            status=gate.status,
            limitations=limitations,
        )
        if evidence is not None
        else None
    )
    return VaspRealOutputPackage(
        task_id=request.task_id,
        run_label=request.run_label,
        output_directory=str(root),
        parsed_result=parsed_result,
        parser_receipt=parser_receipt,
        parser_quality_gate=gate,
        provenance_event=provenance,
        evidence_record=evidence,
        artifact_receipts=artifacts,
        claim_eligibility_ceiling=claim_ceiling,
        limitations=limitations,
    )


def _artifact_sha256(artifacts: list[ArtifactReceipt], filename: str) -> str | None:
    suffix = f".{filename.lower()}"
    for artifact in artifacts:
        if artifact.artifact_id.endswith(suffix):
            return artifact.sha256
    return None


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
