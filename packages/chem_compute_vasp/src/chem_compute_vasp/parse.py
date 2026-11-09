from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ElementTree
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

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

from chem_compute_vasp.fixture_replay import replay_oszicar_fixture
from chem_compute_vasp.force_metrics import parse_force_metrics
from chem_compute_vasp.text_output import (
    ElectronicCycleTracker,
    collect_outcar_error_markers,
    detect_nelm_reached,
)

_NUMBER_PATTERN = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?"
_FLOAT_PATTERN = re.compile(_NUMBER_PATTERN)
_TOTEN_PATTERN = re.compile(r"free\s+energy\s+TOTEN\s*=\s*(\S+)", re.I)
_SHA256_PATTERN = r"^[0-9a-fA-F]{64}$"
_VASP_OUTPUT_FIXTURE_PARSER_ID = "vasp.output.fixture_replay.v2"
_VASP_OUTPUT_FIXTURE_SCHEMA_VERSION = "vasp.output.fixture_replay.v2"
_VASP_OUTPUT_REAL_PARSER_ID = "vasp.output.real_directory.v2"
_VASP_OUTPUT_REAL_SCHEMA_VERSION = "vasp.output.real_directory.v2"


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
    canonical_execution_chain: CanonicalExecutionChain | None = None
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
    canonical_execution_chain: CanonicalExecutionChain | None = None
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
        source_artifacts=[artifact],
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
    qualification_result = QualificationResult.issue(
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
    )
    return VaspParsedOutputPackage(
        parsed_result=replay.parsed_result,
        parser_receipt=parser_receipt,
        qualification_result=qualification_result,
        canonical_execution_chain=bind_parser_execution_chain(
            task_id=task_id,
            parser_receipt=parser_receipt,
            qualification_result=qualification_result,
            run_handle=run_handle,
            canonical_execution_context=canonical_execution_context,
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
    xml_modes: dict[str, list[str]] = {}
    vasprun = _parse_vasprun_text(request.vasprun_text, mode_parameters=xml_modes)
    _bind_static_observations(request.outcar_text, outcar, xml_modes)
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
            "energy_summary": _energy_summary(outcar, vasprun),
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
                    "static_observation" not in outcar
                    and outcar.get("run_header_count", 0) <= 1
                    and outcar["completed"]
                    and outcar["reached_required_accuracy"]
                    and not outcar["nelm_reached"]
                    and outcar["latest_force_block_complete"]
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
        source_artifacts=artifact_receipts,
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
        task_id=request.task_id,
        parser_receipt=parser_receipt,
        qualification_result=qualification_result,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    return VaspParsedOutputPackage(
        parsed_result=parsed_result,
        parser_receipt=parser_receipt,
        qualification_result=qualification_result,
        canonical_execution_chain=canonical_execution_chain,
        parser_quality_gate=gate,
        provenance_event=provenance,
        evidence_record=evidence,
    )


def parse_vasp_real_output_directory(
    request: VaspRealOutputDirectoryRequest,
    *,
    canonical_execution_context: CanonicalExecutionContext | None = None,
    run_handle: RunHandle | None = None,
    collected_artifacts: Mapping[str, ArtifactReceipt] | None = None,
) -> VaspRealOutputPackage:
    """Parse one collected VASP directory without starting or modifying a run.

    The parser deliberately requires an execution-evidence reference and an
    expected final-structure hash before its result can be used by the
    adsorption qualification function.  Reading a directory alone is not
    proof that the files came from an authorized VASP calculation.
    Supplied collected receipts must exactly cover the files read and match
    their bytes; their original identity and metadata are preserved.
    """

    canonical_execution_context = resolve_parser_execution_context(
        task_id=request.task_id,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    source_root = Path(request.output_directory).expanduser().absolute()
    if collected_artifacts is not None and any(
        path.is_symlink() for path in (source_root, *source_root.parents)
    ):
        raise ValueError("collected output directory must not contain symbolic links")
    root = source_root.resolve()
    file_specs = {
        "OUTCAR": ("text/plain", ArtifactRole.RAW_OUTPUT),
        "vasprun.xml": ("application/xml", ArtifactRole.RAW_OUTPUT),
        "CONTCAR": ("text/plain", ArtifactRole.RAW_OUTPUT),
    }
    optional_specs = {
        "POSCAR": ("text/plain", ArtifactRole.RENDERED_INPUT),
    }
    artifacts: list[ArtifactReceipt] = []
    artifacts_by_filename: dict[str, ArtifactReceipt] = {}
    payloads: dict[str, bytes] = {}
    blockers: list[str] = []
    original_artifacts = (
        _checked_collected_output_artifacts(
            request,
            root=root,
            required_files=set(file_specs),
            optional_files=set(optional_specs),
            collected_artifacts=collected_artifacts,
        )
        if collected_artifacts is not None
        else None
    )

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
        if original_artifacts is not None:
            artifact = original_artifacts[filename]
            if artifact.sha256.lower() != sha256(content).hexdigest() or artifact.byte_size != len(
                content
            ):
                raise ValueError(f"collected output bytes do not match original {filename} receipt")
        else:
            artifact = ArtifactReceipt(
                artifact_id=f"artifact.vasp.real.{request.task_id}.{filename.lower()}",
                uri=path.as_uri(),
                sha256=sha256(content).hexdigest(),
                byte_size=len(content),
                media_type=media_type,
                role=role,
                producing_run_id=request.run_label,
            )
        artifacts.append(artifact)
        artifacts_by_filename[filename] = artifact

    outcar = _parse_outcar_text(payloads.get("OUTCAR", b"").decode("utf-8", errors="replace"))
    xml_modes: dict[str, list[str]] = {}
    vasprun = _parse_vasprun_text(
        payloads.get("vasprun.xml", b"").decode("utf-8", errors="replace"),
        mode_parameters=xml_modes,
    )
    _bind_static_observations(
        payloads.get("OUTCAR", b"").decode("utf-8", errors="replace"), outcar, xml_modes
    )
    contcar = _parse_contcar_text(payloads.get("CONTCAR", b"").decode("utf-8", errors="replace"))
    outcar_blockers = _parser_blockers(outcar=outcar, vasprun=vasprun, contcar=contcar)
    blockers.extend(outcar_blockers)
    blockers.extend(
        _structure_identity_blockers(
            payloads.get("POSCAR", b"").decode("utf-8", errors="replace"), contcar
        )
    )
    structure_hashes = {
        "poscar_sha256": _artifact_sha256(artifacts_by_filename, "POSCAR"),
        "contcar_sha256": _artifact_sha256(artifacts_by_filename, "CONTCAR"),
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
                filename: {
                    "sha256": artifact.sha256,
                    "byte_size": artifact.byte_size,
                    "role": str(artifact.role),
                }
                for filename, artifact in artifacts_by_filename.items()
            },
            "outcar_summary": outcar,
            "vasprun_summary": vasprun,
            "contcar_summary": contcar,
            "structure_hashes": structure_hashes,
            "expected_contcar_sha256": request.expected_contcar_sha256,
            "expected_poscar_sha256": request.expected_poscar_sha256,
            "energy_summary": _energy_summary(outcar, vasprun),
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
                    "static_observation" not in outcar
                    and outcar.get("run_header_count", 0) <= 1
                    and outcar["completed"]
                    and outcar["reached_required_accuracy"]
                    and not outcar["nelm_reached"]
                    and outcar["latest_force_block_complete"]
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
            artifact_roles=[ArtifactRole(artifact.role) for artifact in artifacts],
            gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
            gate_statuses=[gate.status],
            provenance_event_refs=[
                DomainRef(ref_id=provenance.event_id, ref_type="provenance_event")
            ],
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
            source_artifacts=artifacts,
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
    canonical_execution_chain = bind_parser_execution_chain(
        task_id=request.task_id,
        parser_receipt=parser_receipt,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    return VaspRealOutputPackage(
        task_id=request.task_id,
        run_label=request.run_label,
        output_directory=str(root),
        parsed_result=parsed_result,
        parser_receipt=parser_receipt,
        canonical_execution_chain=canonical_execution_chain,
        parser_quality_gate=gate,
        provenance_event=provenance,
        evidence_record=evidence,
        artifact_receipts=artifacts,
        claim_eligibility_ceiling=claim_ceiling,
        limitations=limitations,
    )


def _checked_collected_output_artifacts(
    request: VaspRealOutputDirectoryRequest,
    *,
    root: Path,
    required_files: set[str],
    optional_files: set[str],
    collected_artifacts: Mapping[str, ArtifactReceipt],
) -> dict[str, ArtifactReceipt]:
    if not isinstance(collected_artifacts, Mapping):
        raise ValueError("collected artifacts must map parser filenames to original receipts")
    present = set()
    for filename in required_files | optional_files:
        path = root / filename
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(
                "collected output sources must be regular files without symbolic links"
            )
        if path.is_file():
            present.add(filename)
    if not required_files.issubset(present) or set(collected_artifacts) != present:
        raise ValueError("collected artifacts must exactly cover required and present parser files")
    checked = {}
    for filename, artifact in collected_artifacts.items():
        if not isinstance(artifact, ArtifactReceipt):
            raise ValueError("collected outputs require original ArtifactReceipt values")
        # Python validation catches copied bytes/booleans before JSON encoding
        # can normalize them; JSON validation detaches the complete receipt.
        receipt = ArtifactReceipt.model_validate(
            artifact.model_dump(mode="python", warnings=False), strict=True
        )
        receipt = ArtifactReceipt.model_validate_json(receipt.model_dump_json(), strict=True)
        if any(
            not value.strip()
            or value != value.strip()
            or any(character in value for character in "\r\n\0")
            for value in (receipt.artifact_id, receipt.uri, receipt.media_type)
        ):
            raise ValueError("collected artifact identity must be nonempty and normalized")
        if re.fullmatch(_SHA256_PATTERN, receipt.sha256) is None or receipt.byte_size < 0:
            raise ValueError("collected artifact digest or byte size is invalid")
        if receipt.producing_run_id != request.run_label:
            raise ValueError("collected artifact run does not match the requested run label")
        if Path(unquote(urlsplit(receipt.uri).path)).name != filename:
            raise ValueError("collected artifact URI filename does not match the parser source")
        roles = (
            {ArtifactRole.INPUT, ArtifactRole.RENDERED_INPUT}
            if filename == "POSCAR"
            else {ArtifactRole.RAW_OUTPUT}
        )
        if receipt.role not in roles:
            raise ValueError("collected artifact role does not match the parser source")
        checked[filename] = receipt
    if len({artifact.artifact_id for artifact in checked.values()}) != len(checked):
        raise ValueError("collected artifact IDs must be unique")
    return checked


def _artifact_sha256(artifacts: Mapping[str, ArtifactReceipt], filename: str) -> str | None:
    artifact = artifacts.get(filename)
    return artifact.sha256.lower() if artifact is not None else None


def _parse_outcar_text(text: str) -> dict[str, Any]:
    lower = text.lower()
    run_header_count = len(re.findall(r"^\s*vasp\.\d", text, re.M))
    forces = parse_force_metrics(text)
    total_energy_matches = _TOTEN_PATTERN.findall(text)
    total_energy, energy_error = (
        _finite_energy(total_energy_matches[-1]) if total_energy_matches else (None, None)
    )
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
        "nelm_reached": detect_nelm_reached(text),
        "version_line": version_line,
        "total_energy_ev": total_energy,
        "energy_value_error": energy_error,
        **({"run_header_count": run_header_count} if run_header_count > 1 else {}),
        **forces,
    }


def _parse_vasprun_text(
    text: str, *, mode_parameters: dict[str, list[str]] | None = None
) -> dict[str, Any]:
    energy_fields = {
        "e_fr_energy": "free_energy_ev",
        "e_0_energy": "energy_sigma0_ev",
        "e_wo_entrp": "energy_without_entropy_ev",
    }
    empty_energy: dict[str, float | None] = {field: None for field in energy_fields.values()}
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as error:
        return {
            "xml_valid": False,
            "xml_error": str(error),
            **empty_energy,
            "final_energy_block_count": 0,
            "energy_value_errors": [],
            "force_value_errors": [],
            "max_force_ev_per_ang": None,
            "force_row_count": 0,
        }
    calculations = root.findall(".//calculation")
    if mode_parameters is not None:
        mode_parameters.update(
            {
                name: [
                    (node.text or "").strip()
                    for node in root.findall(f"./parameters//i[@name='{name}']")
                ]
                for name in ("NSW", "IBRION")
            }
        )
        mode_parameters["calculation_count"] = [str(len(calculations))]
    calculation = calculations[-1] if calculations else None
    # Ionic-step quantities are direct children. Descendant searches can
    # accidentally replace them with an electronic scstep's values.
    energy_blocks = [] if calculation is None else calculation.findall("energy")
    energy_values = dict(empty_energy)
    energy_errors = []
    seen = set()
    if len(energy_blocks) == 1:
        for node in energy_blocks[0].findall("i"):
            name = node.attrib.get("name")
            if name not in energy_fields:
                continue
            if name in seen:
                energy_errors.append(f"duplicate_{name}")
                energy_values[energy_fields[name]] = None
                continue
            seen.add(name)
            value, energy_error = _finite_energy((node.text or "").strip())
            energy_values[energy_fields[name]] = value
            if energy_error is not None:
                energy_errors.append(f"{energy_error}_{name}")
    forces: list[float] = []
    force_value_errors: list[str] = []
    force_arrays = [] if calculation is None else calculation.findall("varray[@name='forces']")
    for force_array in force_arrays:
        for row_index, vector in enumerate(force_array.findall("v"), start=1):
            tokens = (vector.text or "").split()
            if len(tokens) != 3 or any(_FLOAT_PATTERN.fullmatch(token) is None for token in tokens):
                force_value_errors.append(f"invalid_row_{row_index}")
                continue
            values = [float(value) for value in tokens]
            if not all(math.isfinite(value) for value in values):
                force_value_errors.append(f"nonfinite_row_{row_index}")
                continue
            forces.append(math.sqrt(sum(value**2 for value in values)))
    return {
        "xml_valid": True,
        "xml_error": None,
        **energy_values,
        "final_energy_block_count": len(energy_blocks),
        "energy_value_errors": list(dict.fromkeys(energy_errors)),
        "max_force_ev_per_ang": max(forces) if forces else None,
        "force_row_count": len(forces),
        "force_value_errors": list(dict.fromkeys(force_value_errors)),
    }


def _bind_static_observations(
    text: str, outcar: dict[str, object], xml_modes: dict[str, list[str]]
) -> None:
    outcar_modes = {
        name: re.findall(rf"^\s*{name}\s*=\s*([^;\s]+)", text, re.M) for name in ("NSW", "IBRION")
    }

    def integers(tokens: list[str]) -> list[int] | None:
        if not tokens or any(re.fullmatch(r"[+-]?\d+", token) is None for token in tokens):
            return None
        try:
            return [int(token) for token in tokens]
        except ValueError:
            return None

    # Any explicit zero is a candidate, including a zero among conflicting values.
    if not any(
        re.fullmatch(r"[+-]?0+", token)
        for tokens in (outcar_modes["NSW"], xml_modes.get("NSW", []))
        for token in tokens
    ):
        return
    mode_verified = all(
        values is not None and set(values) == {expected}
        for source in (outcar_modes, xml_modes)
        for name, expected in (("NSW", 0), ("IBRION", -1))
        for values in (integers(source.get(name, [])),)
    )
    tracker = ElectronicCycleTracker()
    for line in text.splitlines():
        tracker.consume_line(line)
    outcar["static_observation"] = {
        "mode_verified": mode_verified,
        "outcar_mode_values": outcar_modes,
        "vasprun_mode_values": {name: xml_modes.get(name, []) for name in ("NSW", "IBRION")},
        "xml_calculation_count": int(xml_modes.get("calculation_count", ["0"])[0]),
        "run_header_count": len(re.findall(r"^\s*vasp\.\d", text, re.M)),
        **tracker.result(),
        "error_markers": collect_outcar_error_markers(text),
    }


def _finite_energy(token: str) -> tuple[float | None, str | None]:
    try:
        value = float(token)
    except ValueError:
        return None, "invalid"
    return (value, None) if math.isfinite(value) else (None, "nonfinite")


def _energy_summary(outcar: dict[str, object], vasprun: dict[str, object]) -> dict[str, object]:
    free_energy = outcar["total_energy_ev"]
    source = "OUTCAR.TOTEN"
    if free_energy is None:
        free_energy = vasprun["free_energy_ev"]
        source = "vasprun.xml.e_fr_energy"
    return {
        "schema_version": "chem_compute_vasp.energy_summary.v2",
        "outcar_toten_ev": outcar["total_energy_ev"],
        "vasprun_free_energy_ev": vasprun["free_energy_ev"],
        "vasprun_e0_energy_ev": vasprun["energy_sigma0_ev"],
        "vasprun_energy_without_entropy_ev": vasprun["energy_without_entropy_ev"],
        "selected_total_energy_ev": free_energy,
        "selected_energy_kind": "free_energy" if free_energy is not None else None,
        "selected_energy_source": source if free_energy is not None else None,
    }


def _parse_contcar_text(text: str) -> dict[str, Any]:
    raw_lines = text.splitlines()
    # The comment is positional and may be empty. Do not shift the header.
    lines = [raw_lines[0].strip()] if raw_lines else []
    lines.extend(line.strip() for line in raw_lines[1:] if line.strip())
    try:
        scale = float(lines[1])
        lattice = [
            [float(value) * scale for value in lines[index].split()] for index in range(2, 5)
        ]
        species = lines[5].split()
        counts = [int(value) for value in lines[6].split()]
        if len(species) != len(counts):
            raise ValueError("species/counts mismatch")
        if not counts or any(count < 0 for count in counts) or sum(counts) <= 0:
            raise ValueError("ion counts must be nonnegative with a positive total")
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


def _structure_identity_blockers(poscar_text: str, contcar: dict[str, Any]) -> list[str]:
    """Compare declared ordered groups from the same buffers as file hashes.

    POSCAR/CONTCAR labels are comments, not POTCAR identity evidence. VASP
    truncates names to two characters; do not reject a normal output solely
    because a longer input label was truncated. Keep group counts distinct,
    even for equal names, since they may refer to different POTCAR entries.
    Coordinates and cell may change during relaxation and are not compared.
    """
    poscar = _parse_contcar_text(poscar_text)
    if not poscar["valid"]:
        return ["poscar_structure_incomplete"]
    if not contcar["valid"]:
        return []  # The existing structure parser reports this failure.
    blockers = []
    if [name[:2] for name in poscar["species"]] != [name[:2] for name in contcar["species"]]:
        blockers.append("poscar_contcar_species_mismatch")
    if poscar["counts"] != contcar["counts"]:
        blockers.append("poscar_contcar_species_counts_mismatch")
    return blockers


def _parser_blockers(
    *,
    outcar: dict[str, Any],
    vasprun: dict[str, Any],
    contcar: dict[str, Any],
) -> list[str]:
    blockers: list[str] = []
    if not outcar["completed"]:
        blockers.append("outcar_not_completed")
    if outcar.get("run_header_count", 0) > 1:
        blockers.append("outcar_multiple_run_headers")
    static = outcar.get("static_observation")
    if static is not None:
        if not static["mode_verified"]:
            blockers.append("outcar_static_mode_unverified")
        if static["cycles"] != 1 or static["xml_calculation_count"] != 1:
            blockers.append("static_single_point_cycle_count_invalid")
        if static["run_header_count"] > 1:
            blockers.append("outcar_static_multiple_run_headers")
        if not static["last_cycle_converged"]:
            blockers.append("outcar_final_electronic_cycle_not_converged")
        blockers.extend(f"outcar_{marker}" for marker in static["error_markers"])
    if not outcar["reached_required_accuracy"] and not (static and static["mode_verified"]):
        blockers.append("outcar_required_accuracy_missing")
    if outcar["nelm_reached"]:
        blockers.append("outcar_nelm_reached")
    if outcar["total_energy_ev"] is None:
        blockers.append("outcar_energy_missing")
    if outcar["energy_value_error"] is not None:
        blockers.append(f"outcar_energy_{outcar['energy_value_error']}")
    if outcar["max_force_ev_per_ang"] is None:
        blockers.append("outcar_force_missing")
    if not outcar["latest_force_block_complete"]:
        blockers.append("outcar_latest_force_block_incomplete")
    if not vasprun["xml_valid"]:
        blockers.append("vasprun_xml_malformed")
    elif vasprun["free_energy_ev"] is None:
        blockers.append("vasprun_free_energy_missing")
    elif vasprun["max_force_ev_per_ang"] is None:
        blockers.append("vasprun_force_missing")
    if not contcar["valid"]:
        blockers.append("contcar_structure_incomplete")
    elif vasprun["force_row_count"] != contcar["atom_count"]:
        blockers.append("vasprun_force_row_count_mismatch")
    blockers.extend(f"vasprun_force_{error}" for error in vasprun["force_value_errors"])
    if vasprun["final_energy_block_count"] > 1:
        blockers.append("vasprun_final_energy_ambiguous")
    blockers.extend(f"vasprun_{error}" for error in vasprun["energy_value_errors"])
    if (
        outcar["total_energy_ev"] is not None
        and vasprun["free_energy_ev"] is not None
        and not math.isclose(
            float(outcar["total_energy_ev"]),
            float(vasprun["free_energy_ev"]),
            rel_tol=0.0,
            abs_tol=1.0e-4,
        )
    ):
        blockers.append("outcar_vasprun_free_energy_mismatch")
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
