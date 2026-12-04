from __future__ import annotations

import math
from typing import Any, TypeGuard, cast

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

_METRIC_UNIT_BINDINGS = {
    "time_window_ps": "ps",
    "sampling_interval_ps": "ps",
    "msd_slope_nm2_per_ps": "nm^2/ps",
    "diffusion_coefficient_candidate_cm2_s": "cm^2/s",
    "energy_drift_kj_per_mol_per_ns": "kJ mol^-1 ns^-1",
    "frame_count": "count",
    "replicate_count": "count",
}

_SUPPORTED_UNIT_SYSTEMS = {"md_fixture_units"}


class MdTrajectoryIndexPackage(BaseModel):
    parsed_result: ParsedResult
    parser_receipt: ParserReceipt
    qualification_result: QualificationResult
    trajectory_quality_gate: GateResult
    provenance_event: ProvenanceEvent
    evidence_record: EvidenceRecord
    canonical_execution_chain: CanonicalExecutionChain | None = None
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
    canonical_execution_context: CanonicalExecutionContext | None = None,
    run_handle: RunHandle | None = None,
) -> MdTrajectoryIndexPackage:
    canonical_execution_context = resolve_parser_execution_context(
        task_id=task_id,
        run_handle=run_handle,
        canonical_execution_context=canonical_execution_context,
    )
    parsed_result = ParsedResult(
        task_id=task_id,
        parser_id="md.trajectory_metrics.fixture_index.v1",
        data=_normalized_metrics(metrics_payload, source_artifact_id=artifact.artifact_id),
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
            "metric_keys": _metric_keys(parsed_result.data),
            "unit_system": parsed_result.data.get("unit_system"),
            "qualification_ceiling": "engineering_validation",
        },
    )
    evidence = EvidenceRecord(
        evidence_id=f"evidence.{task_id}.md-trajectory.fixture-index",
        level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
        artifact_refs=[DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")],
        artifact_roles=cast("list[ArtifactRole]", [artifact.role]),
        gate_refs=[DomainRef(ref_id=gate.gate_id, ref_type="gate_result")],
        gate_statuses=[gate.status],
        provenance_event_refs=[DomainRef(ref_id=provenance.event_id, ref_type="provenance_event")],
        extraction_method="chem_compute_md.index_md_trajectory_fixture",
        confidence="fixture_replay",
        summary="MD trajectory metrics fixture indexed as engineering-only data.",
        limitations=[
            "parser replay is not authorized real compute evidence",
            "indexed trajectory metrics do not prove statistical readiness",
        ],
        metadata={
            "unit_system": parsed_result.data.get("unit_system"),
            "metric_unit_bindings": parsed_result.data.get("unit_bindings", {}),
            "metric_evidence_refs": parsed_result.data.get("metric_evidence_refs", {}),
            "source_artifact_id": artifact.artifact_id,
        },
    )
    parser_receipt = ParserReceipt.from_parsed_result(
        engine=EngineFamily.MD,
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
    return MdTrajectoryIndexPackage(
        parsed_result=parsed_result,
        parser_receipt=parser_receipt,
        qualification_result=qualification_result,
        canonical_execution_chain=canonical_execution_chain,
        trajectory_quality_gate=gate,
        provenance_event=provenance,
        evidence_record=evidence,
    )


def _normalized_metrics(
    metrics_payload: dict[str, Any],
    *,
    source_artifact_id: str,
) -> dict[str, Any]:
    raw_window = metrics_payload.get("time_window_ps", [])
    normalized = {
        "trajectory_id": metrics_payload.get("trajectory_id"),
        "analysis_target": metrics_payload.get("analysis_target"),
        "frame_count": metrics_payload.get("frame_count", 0),
        "time_window_ps": list(raw_window) if isinstance(raw_window, (list, tuple)) else raw_window,
        "sampling_interval_ps": metrics_payload.get("sampling_interval_ps"),
        "replicate_count": metrics_payload.get("replicate_count", 0),
        "msd_slope_nm2_per_ps": metrics_payload.get("msd_slope_nm2_per_ps"),
        "diffusion_coefficient_candidate_cm2_s": metrics_payload.get(
            "diffusion_coefficient_candidate_cm2_s"
        ),
        "energy_drift_kj_per_mol_per_ns": metrics_payload.get("energy_drift_kj_per_mol_per_ns"),
        "pbc_unwrapped": metrics_payload.get("pbc_unwrapped", False),
        "unit_system": metrics_payload.get("unit_system"),
        "limitations": list(metrics_payload.get("limitations", [])),
    }
    normalized["unit_bindings"] = _unit_bindings(normalized)
    normalized["metric_evidence_refs"] = _metric_evidence_refs(
        normalized,
        source_artifact_id,
    )
    return normalized


def _trajectory_quality_gate(
    parsed_result: ParsedResult,
    artifact: ArtifactReceipt,
) -> GateResult:
    blockers: list[str] = []
    data = parsed_result.data
    if not data.get("trajectory_id"):
        blockers.append("trajectory_id_missing")
    frame_count = data.get("frame_count")
    if type(frame_count) is not int or frame_count <= 0:
        blockers.append("trajectory_frames_missing")
    replicate_count = data.get("replicate_count")
    if type(replicate_count) is not int or replicate_count <= 0:
        blockers.append("trajectory_replicate_count_invalid")
    window = data.get("time_window_ps")
    if (
        not isinstance(window, list)
        or len(window) != 2
        or any(not _finite_metric(value) for value in window)
    ):
        blockers.append("trajectory_time_window_invalid")
    elif window[1] <= window[0]:
        blockers.append("trajectory_time_window_not_increasing")
    if data.get("analysis_target") is None:
        blockers.append("analysis_target_missing")
    if data.get("unit_system") not in _SUPPORTED_UNIT_SYSTEMS:
        blockers.append("unit_system_not_supported")
    if not data.get("unit_bindings"):
        blockers.append("metric_unit_bindings_missing")
    for key in (
        "sampling_interval_ps",
        "msd_slope_nm2_per_ps",
        "diffusion_coefficient_candidate_cm2_s",
        "energy_drift_kj_per_mol_per_ns",
    ):
        value = data.get(key)
        if value is None:
            continue
        if not _finite_metric(value):
            blockers.append(f"metric_{key}_invalid_or_nonfinite")
        elif key == "sampling_interval_ps" and value <= 0:
            blockers.append("metric_sampling_interval_ps_must_be_positive")
        elif key in {"msd_slope_nm2_per_ps", "diffusion_coefficient_candidate_cm2_s"} and value < 0:
            blockers.append(f"metric_{key}_must_be_nonnegative")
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
        recommendations=([] if status == GateStatus.PASS else ["inspect MD trajectory fixture"]),
    )


def _unit_bindings(data: dict[str, Any]) -> dict[str, str]:
    if data.get("unit_system") not in _SUPPORTED_UNIT_SYSTEMS:
        return {}
    return {
        key: unit
        for key, unit in _METRIC_UNIT_BINDINGS.items()
        if data.get(key) is not None and _metric_value_valid(key, data.get(key))
    }


def _metric_evidence_refs(
    data: dict[str, Any],
    source_artifact_id: str,
) -> dict[str, list[str]]:
    return {
        key: [source_artifact_id]
        for key in _METRIC_UNIT_BINDINGS
        if data.get(key) is not None and _metric_value_valid(key, data.get(key))
    }


def _metric_keys(data: dict[str, Any]) -> list[str]:
    return sorted(
        key
        for key in _METRIC_UNIT_BINDINGS
        if data.get(key) is not None and _metric_value_valid(key, data.get(key))
    )


_NUMERIC_METRICS = {
    "sampling_interval_ps",
    "msd_slope_nm2_per_ps",
    "diffusion_coefficient_candidate_cm2_s",
    "energy_drift_kj_per_mol_per_ns",
    "frame_count",
    "replicate_count",
}


def _finite_metric(value: object) -> TypeGuard[int | float]:
    if not isinstance(value, (int, float)) or type(value) not in {int, float}:
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _metric_value_valid(key: str, value: object) -> bool:
    if key in {"frame_count", "replicate_count"}:
        return type(value) is int and value > 0
    if key == "time_window_ps":
        return (
            isinstance(value, list)
            and len(value) == 2
            and all(_finite_metric(item) for item in value)
            and value[1] > value[0]
        )
    if key == "sampling_interval_ps":
        return _finite_metric(value) and float(value) > 0
    if key in {"msd_slope_nm2_per_ps", "diffusion_coefficient_candidate_cm2_s"}:
        return _finite_metric(value) and float(value) >= 0
    return key not in _NUMERIC_METRICS or _finite_metric(value)
