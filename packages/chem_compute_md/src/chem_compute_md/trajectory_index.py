from __future__ import annotations

from typing import Any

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


class MdTrajectoryIndexPackage(BaseModel):
    parsed_result: ParsedResult
    trajectory_quality_gate: GateResult
    provenance_event: ProvenanceEvent
    evidence_record: EvidenceRecord
    claim_eligibility_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    rejected_scientific_claims: list[str] = Field(
        default_factory=lambda: [
            "final_diffusion_coefficient",
            "transport_property_publication",
            "published_scientific_conclusion",
        ]
    )
    limitations: list[str] = Field(
        default_factory=lambda: [
            "fixture metrics replay only",
            "no MD backend or authorized real compute was invoked",
            "single trajectory metrics cannot support final transport claims",
        ]
    )


def index_md_trajectory_fixture(
    *,
    task_id: str,
    artifact: ArtifactReceipt,
    metrics_payload: dict[str, Any],
) -> MdTrajectoryIndexPackage:
    parsed_result = ParsedResult(
        task_id=task_id,
        parser_id="md.trajectory_metrics.fixture_index.v1",
        data=_normalized_metrics(metrics_payload),
        artifact_refs=[artifact.artifact_id],
    )
    gate = _trajectory_quality_gate(parsed_result, artifact)
    provenance = ProvenanceEvent(
        event_id=f"provenance.{task_id}.md-trajectory.fixture-index",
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
        evidence_id=f"evidence.{task_id}.md-trajectory.fixture-index",
        level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
        artifact_refs=[DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")],
        artifact_roles=[artifact.role],
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        gate_statuses=[gate.status],
        provenance_event_refs=[
            DomainRef(ref_id=provenance.event_id, ref_type="provenance_event")
        ],
        extraction_method="chem_compute_md.index_md_trajectory_fixture",
        confidence="fixture_replay",
        summary="MD trajectory metrics fixture indexed as engineering-only data.",
        limitations=[
            "parser replay is not authorized real compute evidence",
            "indexed trajectory metrics do not prove statistical readiness",
        ],
    )
    return MdTrajectoryIndexPackage(
        parsed_result=parsed_result,
        trajectory_quality_gate=gate,
        provenance_event=provenance,
        evidence_record=evidence,
    )


def _normalized_metrics(metrics_payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "trajectory_id": metrics_payload.get("trajectory_id"),
        "analysis_target": metrics_payload.get("analysis_target"),
        "frame_count": metrics_payload.get("frame_count", 0),
        "time_window_ps": list(metrics_payload.get("time_window_ps", [])),
        "sampling_interval_ps": metrics_payload.get("sampling_interval_ps"),
        "replicate_count": metrics_payload.get("replicate_count", 0),
        "msd_slope_nm2_per_ps": metrics_payload.get("msd_slope_nm2_per_ps"),
        "diffusion_coefficient_candidate_cm2_s": metrics_payload.get(
            "diffusion_coefficient_candidate_cm2_s"
        ),
        "energy_drift_kj_per_mol_per_ns": metrics_payload.get(
            "energy_drift_kj_per_mol_per_ns"
        ),
        "pbc_unwrapped": metrics_payload.get("pbc_unwrapped", False),
        "unit_system": metrics_payload.get("unit_system"),
        "limitations": list(metrics_payload.get("limitations", [])),
    }


def _trajectory_quality_gate(
    parsed_result: ParsedResult,
    artifact: ArtifactReceipt,
) -> GateResult:
    blockers: list[str] = []
    data = parsed_result.data
    if not data.get("trajectory_id"):
        blockers.append("trajectory_id_missing")
    if int(data.get("frame_count") or 0) <= 0:
        blockers.append("trajectory_frames_missing")
    if data.get("analysis_target") is None:
        blockers.append("analysis_target_missing")
    status = GateStatus.PASS if not blockers else GateStatus.BLOCKED
    return GateResult(
        gate_id=f"md.trajectory_quality.{parsed_result.task_id}",
        status=status,
        severity=Severity.INFO if status == GateStatus.PASS else Severity.HIGH,
        message=(
            "MD trajectory metrics fixture contains an indexable target and frames."
            if status == GateStatus.PASS
            else "MD trajectory metrics fixture is missing required index fields."
        ),
        evidence_refs=[artifact.artifact_id],
        blockers=blockers,
        recommendations=(
            [] if status == GateStatus.PASS else ["inspect MD trajectory fixture"]
        ),
    )
