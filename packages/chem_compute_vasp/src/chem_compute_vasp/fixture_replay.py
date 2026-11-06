from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    EvidenceRecord,
    GateResult,
    GateStatus,
    ParsedResult,
    ProvenanceEvent,
    ProvenanceEventKind,
    Quantity,
    QuantityKind,
    Severity,
)

OSZICAR_FIXTURE_REPLAY_PARSER_ID = "vasp.oszicar.fixture_replay.v1"
OSZICAR_REPLAY_SCHEMA_VERSION = "vasp.oszicar.replay.v1"
NUMBER_PATTERN = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?"
IONIC_SUMMARY_PATTERN = re.compile(
    rf"^\s*(\d+(?:\.\d+)?)\s+F=\s*({NUMBER_PATTERN})\s+E0=\s*({NUMBER_PATTERN})(?:\s+d\s*E\s*=\s*({NUMBER_PATTERN}))?",
    re.MULTILINE,
)
SCF_STEP_PATTERN = re.compile(rf"^\s*(DAV|RMM|CGA):\s*(\d+)\s+({NUMBER_PATTERN})", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class ParserFixtureReplay:
    parsed_result: ParsedResult
    gate_result: GateResult
    provenance_event: ProvenanceEvent
    evidence_record: EvidenceRecord


def replay_oszicar_fixture(
    *,
    task_id: str,
    artifact: ArtifactReceipt,
    text: str,
) -> ParserFixtureReplay:
    parsed_data = _parse_oszicar_text(text)
    artifact_ref = DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")
    parsed = ParsedResult(
        task_id=task_id,
        parser_id=OSZICAR_FIXTURE_REPLAY_PARSER_ID,
        data=parsed_data,
        artifact_refs=[artifact.artifact_id],
    )
    gate_status = GateStatus.PASS if parsed_data["ionic_step_count"] > 0 else GateStatus.FAIL
    gate = GateResult(
        gate_id="vasp.oszicar.fixture_replay.parser_quality",
        status=gate_status,
        severity=Severity.INFO if gate_status == GateStatus.PASS else Severity.HIGH,
        message=(
            "OSZICAR fixture replay parsed ionic energy rows and convergence summary."
            if gate_status == GateStatus.PASS
            else "OSZICAR fixture replay found no ionic energy rows."
        ),
        evidence_refs=[f"evidence.parser_replay.{artifact.artifact_id}"],
        metrics={
            "ionic_steps_completed": Quantity(
                kind=QuantityKind.DIMENSIONLESS,
                value=parsed_data["convergence_summary"]["ionic_steps_completed"],
                unit="count",
            ),
            "latest_electronic_iterations": Quantity(
                kind=QuantityKind.DIMENSIONLESS,
                value=parsed_data["convergence_summary"]["latest_electronic_iterations"] or 0,
                unit="count",
            ),
        },
    )
    provenance = ProvenanceEvent(
        event_id=f"prov.parser_replay.{artifact.artifact_id}",
        kind=ProvenanceEventKind.RESULT_PARSED,
        artifact_refs=[artifact_ref],
        metadata={
            "parser_id": OSZICAR_FIXTURE_REPLAY_PARSER_ID,
            "fixture_replay": True,
            "task_id": task_id,
        },
    )
    evidence = EvidenceRecord(
        evidence_id=f"evidence.parser_replay.{artifact.artifact_id}",
        level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
        artifact_refs=[artifact_ref],
        artifact_roles=[ArtifactRole(artifact.role)],
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        gate_statuses=[gate.status],
        provenance_event_refs=[DomainRef(ref_id=provenance.event_id, ref_type="provenance_event")],
        extraction_method=OSZICAR_FIXTURE_REPLAY_PARSER_ID,
        summary="VASP OSZICAR fixture replay parsed synthetic ionic energy rows.",
        limitations=[
            "cannot support accepted scientific claims",
            "No VASP executable, real compute, convergence gate, or scientific release was executed.",
        ],
        metadata={
            "parser_id": OSZICAR_FIXTURE_REPLAY_PARSER_ID,
            "fixture_replay": True,
            "schema_version": OSZICAR_REPLAY_SCHEMA_VERSION,
            "convergence_summary": parsed_data["convergence_summary"],
        },
    )
    return ParserFixtureReplay(
        parsed_result=parsed,
        gate_result=gate,
        provenance_event=provenance,
        evidence_record=evidence,
    )


def _parse_oszicar_text(text: str) -> dict[str, Any]:
    ionic_steps: list[dict[str, float | int | str | None]] = []
    current_scf_count = 0
    current_solver: str | None = None
    current_scf_iteration: int | None = None
    for raw_line in (text or "").splitlines():
        line = raw_line.rstrip()
        scf_match = SCF_STEP_PATTERN.search(line)
        if scf_match:
            current_solver = scf_match.group(1)
            current_scf_iteration = int(scf_match.group(2))
            current_scf_count += 1
            continue
        ionic_match = IONIC_SUMMARY_PATTERN.search(line)
        if not ionic_match:
            continue
        step = float(ionic_match.group(1))
        ionic_steps.append(
            {
                "step": int(step) if step.is_integer() else step,
                "free_energy_ev": float(ionic_match.group(2)),
                "energy_without_entropy_ev": float(ionic_match.group(3)),
                "delta_energy_ev": float(ionic_match.group(4)) if ionic_match.group(4) else None,
                "scf_iterations": (
                    max(current_scf_count, current_scf_iteration)
                    if current_scf_iteration is not None
                    else (current_scf_count or None)
                ),
                "solver": current_solver,
            }
        )
        current_scf_count = 0
        current_solver = None
        current_scf_iteration = None
    latest = ionic_steps[-1] if ionic_steps else {}
    convergence_summary = {
        "ionic_steps_completed": len(ionic_steps),
        "latest_ionic_step": latest.get("step"),
        "latest_electronic_iterations": latest.get("scf_iterations"),
        "latest_solver": latest.get("solver"),
        "electronic_converged": latest.get("scf_iterations") is not None,
        "ionic_converged": False,
        "latest_delta_energy_ev": latest.get("delta_energy_ev"),
    }
    return {
        "schema_version": OSZICAR_REPLAY_SCHEMA_VERSION,
        "ionic_steps": ionic_steps,
        "ionic_step_count": len(ionic_steps),
        "recent_completed_scf_iterations": [
            item["scf_iterations"] for item in ionic_steps if item.get("scf_iterations") is not None
        ],
        "latest_ionic_step": latest.get("step"),
        "latest_free_energy_ev": latest.get("free_energy_ev"),
        "latest_energy_without_entropy_ev": latest.get("energy_without_entropy_ev"),
        "latest_delta_energy_ev": latest.get("delta_energy_ev"),
        "latest_scf_iterations": latest.get("scf_iterations"),
        "latest_solver": latest.get("solver"),
        "convergence_summary": convergence_summary,
    }
