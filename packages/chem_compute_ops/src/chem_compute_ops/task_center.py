from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from chem_compute_core.contracts import ClaimEligibility
from chem_compute_core.state_center import (
    ParticipantStatus,
    StateExplanationModel,
    StateTransitionRequest,
    build_state_explanation,
    record_state_transition,
)
from pydantic import BaseModel, Field, model_validator

from chem_compute_core import SideEffectLevel


class TaskCenterAdmissionState(StrEnum):
    ADMITTED = "admitted"
    BLOCKED = "blocked"


class TaskCenterAdmissionRequest(BaseModel):
    admission_id: str = Field(min_length=1)
    research_decision_package_ref: str = Field(min_length=1)
    campaign_ref: str = Field(min_length=1)
    task_graph_ref: str = Field(min_length=1)
    task_node_refs: list[str] = Field(min_length=1)
    node_payloads: list[dict[str, Any]] = Field(min_length=1)
    authorization_ticket_refs: list[str] = Field(default_factory=list)
    artifact_expectation_refs: list[str] = Field(default_factory=list)
    provenance_expectation_refs: list[str] = Field(default_factory=list)
    evidence_expectation_refs: list[str] = Field(default_factory=list)
    requested_side_effect_level: SideEffectLevel = SideEffectLevel.P0
    qualification_ceiling: str = "engineering_validation_only"
    operator: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_declared_node_payloads(self) -> TaskCenterAdmissionRequest:
        payload_node_ids = {
            node_id
            for payload in self.node_payloads
            if isinstance((node_id := payload.get("node_id")), str) and node_id.strip()
        }
        if not payload_node_ids:
            raise ValueError("node_payloads must include node_id values")
        return self


class TaskCenterAdmissionRecordModel(BaseModel):
    admission_id: str
    admission_state: TaskCenterAdmissionState
    research_decision_package_ref: str
    campaign_ref: str
    task_graph_ref: str
    task_node_refs: list[str]
    task_center_state_ref: str
    node_readiness: dict[str, str]
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str]
    authorization_ticket_refs: list[str] = Field(default_factory=list)
    artifact_expectation_refs: list[str] = Field(default_factory=list)
    provenance_expectation_refs: list[str] = Field(default_factory=list)
    evidence_expectation_refs: list[str] = Field(default_factory=list)
    requested_side_effect_level: SideEffectLevel
    qualification_ceiling: str
    operator: str
    entered_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUT_FIELDS))


_FORBIDDEN_OUTPUT_FIELDS = {
    "accepted_claim",
    "capability_promoted",
    "final_domain_input",
    "final_success",
    "remote_submit_receipt",
    "run_handle",
    "scientific_conclusion",
}


def admit_task_graph_to_task_center(
    request: TaskCenterAdmissionRequest,
) -> TaskCenterAdmissionRecordModel:
    blockers = _admission_blockers(request)
    admitted = not blockers
    payload_node_ids = [
        str(payload["node_id"]) for payload in request.node_payloads if "node_id" in payload
    ]
    node_readiness = {
        node_id: ("admitted" if admitted else "blocked")
        for node_id in [*request.task_node_refs, *payload_node_ids]
    }
    return TaskCenterAdmissionRecordModel(
        admission_id=request.admission_id,
        admission_state=(
            TaskCenterAdmissionState.ADMITTED if admitted else TaskCenterAdmissionState.BLOCKED
        ),
        research_decision_package_ref=request.research_decision_package_ref,
        campaign_ref=request.campaign_ref,
        task_graph_ref=request.task_graph_ref,
        task_node_refs=request.task_node_refs,
        task_center_state_ref=f"taskcenter.state.{request.admission_id}",
        node_readiness=node_readiness,
        blockers=blockers,
        warnings=["fixture-local admission only; persistent TaskCenter state is not implemented"],
        next_actions=(
            ["await_taskcenter_persistence_slice"]
            if admitted
            else ["return_to_research_decision_or_parameter_gate"]
        ),
        authorization_ticket_refs=request.authorization_ticket_refs,
        artifact_expectation_refs=request.artifact_expectation_refs,
        provenance_expectation_refs=request.provenance_expectation_refs,
        evidence_expectation_refs=request.evidence_expectation_refs,
        requested_side_effect_level=request.requested_side_effect_level,
        qualification_ceiling=request.qualification_ceiling,
        operator=request.operator,
    )


def explain_task_center_admission_state(
    admission: TaskCenterAdmissionRecordModel,
) -> StateExplanationModel:
    current_state = (
        "ready_to_dispatch"
        if admission.admission_state == TaskCenterAdmissionState.ADMITTED
        else "blocked"
    )
    transition = record_state_transition(
        StateTransitionRequest(
            transition_id=f"state.transition.{admission.admission_id}",
            authoritative_ref=admission.task_graph_ref,
            state_family="task_graph",
            previous_state="validated",
            current_state=current_state,
            actor=admission.operator,
            blockers=admission.blockers,
            warnings=admission.warnings,
            next_actions=admission.next_actions,
            evidence_refs=admission.evidence_expectation_refs,
            qualification_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
            participant_status={
                "taskcenter": (
                    ParticipantStatus.PARTICIPATING
                    if admission.admission_state == TaskCenterAdmissionState.ADMITTED
                    else ParticipantStatus.FAILED
                )
            },
            requested_side_effect_level=admission.requested_side_effect_level,
            metadata={
                "admission_id": admission.admission_id,
                "admission_state": admission.admission_state,
                "campaign_ref": admission.campaign_ref,
                "research_decision_package_ref": admission.research_decision_package_ref,
                "task_center_state_ref": admission.task_center_state_ref,
                "task_node_refs": admission.task_node_refs,
                "node_readiness": admission.node_readiness,
                "authorization_ticket_refs": admission.authorization_ticket_refs,
                "artifact_expectation_refs": admission.artifact_expectation_refs,
                "provenance_expectation_refs": admission.provenance_expectation_refs,
            },
        )
    )
    return build_state_explanation(transition)


def _admission_blockers(request: TaskCenterAdmissionRequest) -> list[str]:
    blockers: list[str] = []
    if request.requested_side_effect_level != SideEffectLevel.P0:
        blockers.append("only_p0_local_admission_supported")
    if not request.authorization_ticket_refs:
        blockers.append("missing_authorization_ticket_ref")
    if not request.artifact_expectation_refs:
        blockers.append("missing_artifact_expectation_ref")
    if not request.provenance_expectation_refs:
        blockers.append("missing_provenance_expectation_ref")
    if not request.evidence_expectation_refs:
        blockers.append("missing_evidence_expectation_ref")

    for payload in request.node_payloads:
        node_id = str(payload.get("node_id", "unknown-node"))
        if payload.get("research_decision_package_ref") != request.research_decision_package_ref:
            blockers.append(f"missing_research_decision_package_ref:{node_id}")
        if not _non_empty_str(payload.get("method_decision_ref")):
            blockers.append(f"missing_method_decision_ref:{node_id}")
        if not _non_empty_str(payload.get("modeling_decision_ref")):
            blockers.append(f"missing_modeling_decision_ref:{node_id}")
        if not _non_empty_list(payload.get("parameter_decision_set_refs")):
            blockers.append(f"missing_parameter_decision_set_ref:{node_id}")
        if not _non_empty_list(payload.get("approval_refs")):
            blockers.append(f"missing_approval_ref:{node_id}")
        if not _non_empty_list(payload.get("preflight_gate_refs")):
            blockers.append(f"missing_preflight_gate_ref:{node_id}")
        if not _non_empty_list(payload.get("artifact_expectation_refs")):
            blockers.append(f"missing_node_artifact_expectation_ref:{node_id}")
        if not _non_empty_list(payload.get("evidence_expectation_refs")):
            blockers.append(f"missing_node_evidence_expectation_ref:{node_id}")
        if payload.get("execution_approved") is True:
            blockers.append(f"execution_approved_before_taskcenter_gate:{node_id}")
        if payload.get("final_domain_input_ready") is True:
            blockers.append(f"final_domain_input_ready_before_taskcenter_gate:{node_id}")
    return sorted(dict.fromkeys(blockers))


def _non_empty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _non_empty_list(value: object) -> bool:
    return isinstance(value, list) and bool(value)
