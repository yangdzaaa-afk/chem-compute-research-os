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
    Severity,
)

OSZICAR_FIXTURE_REPLAY_PARSER_ID = "vasp.oszicar.fixture_replay.v1"
OSZICAR_REPLAY_SCHEMA_VERSION = "vasp.oszicar.replay.v1"
NUMBER_PATTERN = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?"
IONIC_SUMMARY_PATTERN = re.compile(
    rf"^\s*(\d+(?:\.\d+)?)\s+F=\s*({NUMBER_PATTERN})\s+E0=\s*({NUMBER_PATTERN})(?:\s+d\s*E\s*=\s*({NUMBER_PATTERN}))?",
    re.MULTILINE,
)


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
            "OSZICAR fixture replay parsed ionic energy rows."
            if gate_status == GateStatus.PASS
            else "OSZICAR fixture replay found no ionic energy rows."
        ),
        evidence_refs=[f"evidence.parser_replay.{artifact.artifact_id}"],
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
        },
    )
    return ParserFixtureReplay(
        parsed_result=parsed,
        gate_result=gate,
        provenance_event=provenance,
        evidence_record=evidence,
    )


def _parse_oszicar_text(text: str) -> dict[str, Any]:
    ionic_steps: list[dict[str, float | int | None]] = []
    for (
        step_text,
        free_energy_text,
        energy_without_entropy_text,
        delta_energy_text,
    ) in IONIC_SUMMARY_PATTERN.findall(text or ""):
        step = float(step_text)
        ionic_steps.append(
            {
                "step": int(step) if step.is_integer() else step,
                "free_energy_ev": float(free_energy_text),
                "energy_without_entropy_ev": float(energy_without_entropy_text),
                "delta_energy_ev": float(delta_energy_text) if delta_energy_text else None,
            }
        )
    latest = ionic_steps[-1] if ionic_steps else {}
    return {
        "schema_version": OSZICAR_REPLAY_SCHEMA_VERSION,
        "ionic_steps": ionic_steps,
        "ionic_step_count": len(ionic_steps),
        "latest_ionic_step": latest.get("step"),
        "latest_free_energy_ev": latest.get("free_energy_ev"),
        "latest_energy_without_entropy_ev": latest.get("energy_without_entropy_ev"),
        "latest_delta_energy_ev": latest.get("delta_energy_ev"),
    }
