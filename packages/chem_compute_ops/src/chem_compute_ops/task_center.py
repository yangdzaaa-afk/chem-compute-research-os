from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from chem_compute_core.contracts import ClaimEligibility
from chem_compute_core.state_center import (
    ParticipantStatus,
    StateExplanationModel,
    StateTransitionRecordModel,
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
    research_decision_package: object
    campaign_spec: object
    task_graph: object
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
        _validate_task_center_admission_request(self)
        return self


class TaskCenterAdmissionRecordModel(BaseModel):
    admission_id: str
    admission_state: TaskCenterAdmissionState
    research_decision_package_ref: str
    campaign_ref: str
    task_graph_ref: str
    task_graph_contract_version: str
    source_package_sha256: str
    task_graph_sha256: str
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


class LocalExecutionReadinessPackageModel(BaseModel):
    readiness_package_id: str
    closure_level: str = "L3_fixture_local_execution_readiness"
    admission_state: TaskCenterAdmissionState
    dispatch_approval_state: str = "not_dispatch_approved"
    research_decision_package_ref: str
    campaign_ref: str
    task_graph_ref: str
    task_graph_contract_version: str
    source_package_sha256: str
    task_graph_sha256: str
    task_node_refs: list[str]
    task_center_admission_ref: str
    task_center_state_ref: str
    state_explanation_ref: str
    state_explanation_current_state: str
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
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: sorted(_READINESS_FORBIDDEN_OUTPUT_FIELDS)
    )


_FORBIDDEN_OUTPUT_FIELDS: set[str] = {
    "accepted_claim",
    "capability_promoted",
    "final_domain_input",
    "final_success",
    "remote_submit_receipt",
    "run_handle",
    "scientific_conclusion",
}

_READINESS_FORBIDDEN_OUTPUT_FIELDS: set[str] = _FORBIDDEN_OUTPUT_FIELDS | {
    "artifact_store_write",
    "capability_promotion",
    "claim_release",
    "evidence_ledger_write",
    "provenance_store_write",
    "runner_handle",
}


def admit_task_graph_to_task_center(
    request: TaskCenterAdmissionRequest,
) -> TaskCenterAdmissionRecordModel:
    _validate_task_center_admission_request(request)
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
        task_graph_contract_version=_contract_field(
            request.task_graph,
            "contract_version",
        ),
        source_package_sha256=_contract_field(
            request.task_graph,
            "source_package_sha256",
        ),
        task_graph_sha256=_contract_field(request.task_graph, "graph_sha256"),
        task_node_refs=request.task_node_refs,
        task_center_state_ref=f"taskcenter.state.{request.admission_id}",
        node_readiness=node_readiness,
        blockers=blockers,
        warnings=[
            "admission is in-memory until PersistentTaskAuthority.write_task_center_admission(); dispatch remains unavailable"
        ],
        next_actions=(
            ["persist_taskcenter_admission_before_dispatch"]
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


def build_task_center_admission_transition(
    admission: TaskCenterAdmissionRecordModel,
) -> StateTransitionRecordModel:
    current_state = (
        "persistence_pending"
        if admission.admission_state == TaskCenterAdmissionState.ADMITTED
        else "blocked"
    )
    return record_state_transition(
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
                "task_graph_contract_version": admission.task_graph_contract_version,
                "source_package_sha256": admission.source_package_sha256,
                "task_graph_sha256": admission.task_graph_sha256,
                "task_center_state_ref": admission.task_center_state_ref,
                "task_node_refs": admission.task_node_refs,
                "node_readiness": admission.node_readiness,
                "authorization_ticket_refs": admission.authorization_ticket_refs,
                "artifact_expectation_refs": admission.artifact_expectation_refs,
                "provenance_expectation_refs": admission.provenance_expectation_refs,
            },
        )
    )


def explain_task_center_admission_state(
    admission: TaskCenterAdmissionRecordModel,
) -> StateExplanationModel:
    return build_state_explanation(build_task_center_admission_transition(admission))


def build_local_execution_readiness_package(
    *,
    research_decision_package: object,
    campaign_spec: object,
    task_graph: object,
    admission: TaskCenterAdmissionRecordModel,
    state_explanation: StateExplanationModel,
) -> LocalExecutionReadinessPackageModel:
    package, campaign, graph = _validated_research_task_graph_inputs(
        research_decision_package,
        campaign_spec,
        task_graph,
    )
    research_decision_package_ref = _object_field(
        package,
        "research_decision_package_id",
    )
    campaign_ref = _object_field(campaign, "campaign_id")
    task_graph_ref = _object_field(graph, "task_graph_id")
    task_graph_node_refs = [
        _object_field(node, "node_id")
        for node in _object_field(graph, "nodes")
        if _object_field(node, "is_executable") is True
    ]
    mismatches: list[str] = []
    if research_decision_package_ref != admission.research_decision_package_ref:
        mismatches.append("research_decision_package_ref")
    if campaign_ref != admission.campaign_ref:
        mismatches.append("campaign_ref")
    if task_graph_ref != admission.task_graph_ref:
        mismatches.append("task_graph_ref")
    if task_graph_node_refs != admission.task_node_refs:
        mismatches.append("task_node_refs")
    if _object_field(graph, "contract_version") != admission.task_graph_contract_version:
        mismatches.append("task_graph_contract_version")
    if _object_field(graph, "source_package_sha256") != admission.source_package_sha256:
        mismatches.append("source_package_sha256")
    if _object_field(graph, "graph_sha256") != admission.task_graph_sha256:
        mismatches.append("task_graph_sha256")
    if state_explanation.authoritative_ref != admission.task_graph_ref:
        mismatches.append("state_explanation.authoritative_ref")
    if state_explanation.metadata.get("admission_id") != admission.admission_id:
        mismatches.append("state_explanation.metadata.admission_id")
    if state_explanation.blockers != admission.blockers:
        mismatches.append("state_explanation.blockers")
    if state_explanation.next_actions != admission.next_actions:
        mismatches.append("state_explanation.next_actions")
    if mismatches:
        raise ValueError(
            "local execution readiness inputs do not share refs: " + ", ".join(mismatches)
        )

    return LocalExecutionReadinessPackageModel(
        readiness_package_id=f"local.execution_readiness.{admission.admission_id}",
        admission_state=admission.admission_state,
        research_decision_package_ref=admission.research_decision_package_ref,
        campaign_ref=admission.campaign_ref,
        task_graph_ref=admission.task_graph_ref,
        task_graph_contract_version=admission.task_graph_contract_version,
        source_package_sha256=admission.source_package_sha256,
        task_graph_sha256=admission.task_graph_sha256,
        task_node_refs=admission.task_node_refs,
        task_center_admission_ref=admission.admission_id,
        task_center_state_ref=admission.task_center_state_ref,
        state_explanation_ref=f"state.explanation.{admission.admission_id}",
        state_explanation_current_state=state_explanation.current_state,
        node_readiness=admission.node_readiness,
        blockers=admission.blockers,
        warnings=list(dict.fromkeys([*admission.warnings, *state_explanation.warnings])),
        next_actions=admission.next_actions,
        authorization_ticket_refs=admission.authorization_ticket_refs,
        artifact_expectation_refs=admission.artifact_expectation_refs,
        provenance_expectation_refs=admission.provenance_expectation_refs,
        evidence_expectation_refs=admission.evidence_expectation_refs,
        requested_side_effect_level=admission.requested_side_effect_level,
        qualification_ceiling=admission.qualification_ceiling,
        operator=admission.operator,
    )


def _admission_blockers(request: TaskCenterAdmissionRequest) -> list[str]:
    blockers: list[str] = []
    campaign_domain_nodes = _contract_list(request.campaign_spec, "domain_nodes")
    if request.node_payloads != campaign_domain_nodes:
        blockers.append("node_payloads_not_campaign_bound")
    expected_artifact_refs = list(
        dict.fromkeys(
            ref
            for payload in campaign_domain_nodes
            for ref in payload.get("artifact_expectation_refs", [])
        )
    )
    expected_evidence_refs = list(
        dict.fromkeys(
            ref
            for payload in campaign_domain_nodes
            for ref in payload.get("evidence_expectation_refs", [])
        )
    )
    if request.artifact_expectation_refs != expected_artifact_refs:
        blockers.append("artifact_expectation_refs_not_campaign_bound")
    if request.evidence_expectation_refs != expected_evidence_refs:
        blockers.append("evidence_expectation_refs_not_campaign_bound")
    if request.provenance_expectation_refs != _contract_list(
        request.task_graph,
        "provenance_refs",
    ):
        blockers.append("provenance_expectation_refs_not_taskgraph_bound")
    if request.qualification_ceiling != _contract_field(
        request.task_graph,
        "qualification_ceiling",
    ):
        blockers.append("qualification_ceiling_not_taskgraph_bound")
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


def _validated_research_task_graph_inputs(
    research_decision_package: object,
    campaign_spec: object,
    task_graph: object,
) -> tuple[object, object, object]:
    package = _revalidate_contract_model(
        research_decision_package,
        expected_module="chem_compute_campaign.research_decision",
        expected_type="ResearchDecisionPackageModel",
    )
    campaign = _revalidate_contract_model(
        campaign_spec,
        expected_module="chem_compute_campaign.research_decision",
        expected_type="CampaignSpecModel",
    )
    graph = _revalidate_contract_model(
        task_graph,
        expected_module="chem_compute_campaign.task_graph",
        expected_type="ResearchDecisionTaskGraphModel",
    )
    if (
        _contract_field(graph, "contract_version")
        != "chem_compute_campaign.research_decision_task_graph.v2"
    ):
        raise ValueError("unsupported research decision TaskGraph contract")
    validate_source_binding = getattr(graph, "validate_source_binding", None)
    if not callable(validate_source_binding):
        raise ValueError("ResearchDecisionTaskGraphModel binding validator is required")
    validate_source_binding(package, campaign)
    return package, campaign, graph


def _validate_task_center_admission_request(
    request: TaskCenterAdmissionRequest,
) -> None:
    package, campaign, graph = _validated_research_task_graph_inputs(
        request.research_decision_package,
        request.campaign_spec,
        request.task_graph,
    )
    _require_contract_ref(
        request.research_decision_package_ref,
        _contract_field(package, "research_decision_package_id"),
        "research_decision_package_ref",
    )
    _require_contract_ref(
        request.campaign_ref,
        _contract_field(campaign, "campaign_id"),
        "campaign_ref",
    )
    _require_contract_ref(
        request.task_graph_ref,
        _contract_field(graph, "task_graph_id"),
        "task_graph_ref",
    )
    executable_node_refs = [
        _contract_field(node, "node_id")
        for node in _contract_list(graph, "nodes")
        if _contract_field(node, "is_executable") is True
    ]
    if request.task_node_refs != executable_node_refs:
        raise ValueError("task_node_refs must match executable TaskGraph nodes")
    payload_node_ids = {
        node_id
        for payload in request.node_payloads
        if isinstance((node_id := payload.get("node_id")), str) and node_id.strip()
    }
    if not payload_node_ids:
        raise ValueError("node_payloads must include node_id values")


def _revalidate_contract_model(
    source: object,
    *,
    expected_module: str,
    expected_type: str,
) -> object:
    source_type = type(source)
    if source_type.__module__ != expected_module or source_type.__name__ != expected_type:
        raise ValueError(f"{expected_type} is required")
    model_dump = getattr(source, "model_dump", None)
    model_validate = getattr(source_type, "model_validate", None)
    if not callable(model_dump) or not callable(model_validate):
        raise ValueError(f"{expected_type} must support model revalidation")
    return model_validate(model_dump(mode="python"))


def _contract_field(source: object, field_name: str) -> Any:
    if isinstance(source, dict):
        value = source.get(field_name)
    else:
        value = getattr(source, field_name, None)
    if value is None:
        raise ValueError(f"{field_name} is required by the TaskGraph contract")
    return value


def _contract_list(source: object, field_name: str) -> list[Any]:
    value = _contract_field(source, field_name)
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list")
    return value


def _require_contract_ref(actual: str, expected: object, field_name: str) -> None:
    if actual != expected:
        raise ValueError(f"{field_name} must match typed TaskGraph inputs")


def _object_field(source: object, field_name: str) -> Any:
    if isinstance(source, dict):
        value = source.get(field_name)
    else:
        value = getattr(source, field_name, None)
    if value is None:
        raise ValueError(f"{field_name} is required for local execution readiness")
    return value
