from __future__ import annotations

import json
from collections.abc import Mapping
from enum import StrEnum
from hashlib import sha256
from typing import Any, Final, Literal

from chem_compute_core.contracts import DomainRef, WorkflowEdge, WorkflowGraph, WorkflowNode
from chem_compute_core.models_state import TaskGraphModel, TaskNodeModel
from chem_compute_core.recovery_receipts import (
    CompletionOutputReceipt,
    completion_receipt_blockers,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

_TASK_NODE_SEQUENCE: Final = (
    "research_decision_package",
    "preflight_gate",
    "domain_task_plan",
    "artifact_evidence_plan",
    "qualification_boundary",
)
RESEARCH_DECISION_TASK_GRAPH_CONTRACT_VERSION: Final = (
    "chem_compute_campaign.research_decision_task_graph.v2"
)


class ResearchDecisionTaskEdgeModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_node_id: str
    target_node_id: str
    relation: str
    artifact_or_evidence_role: str
    readiness_condition: str
    invalidation_condition: str

    @model_validator(mode="after")
    def validate_research_decision_edge(self) -> ResearchDecisionTaskEdgeModel:
        _require_non_empty(self.source_node_id, "source_node_id")
        _require_non_empty(self.target_node_id, "target_node_id")
        _require_non_empty(self.relation, "relation")
        _require_non_empty(
            self.artifact_or_evidence_role,
            "artifact_or_evidence_role",
        )
        _require_non_empty(self.readiness_condition, "readiness_condition")
        _require_non_empty(self.invalidation_condition, "invalidation_condition")
        if self.source_node_id == self.target_node_id:
            raise ValueError("ResearchDecision TaskGraph edges cannot be self-referential")
        return self


class ResearchDecisionTaskNodeModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    node_id: str
    node_type: str
    engine_family: str
    owner_package: str
    task_ref_id: str
    task_ref_type: str
    depends_on: list[str] = Field(default_factory=list)
    research_decision_package_ref: str
    selected_workflow_ref: str | None = None
    selected_workflow_type: str | None = None
    method_decision_ref: str | None = None
    modeling_decision_ref: str | None = None
    parameter_decision_set_refs: list[str] = Field(default_factory=list)
    approval_refs: list[str] = Field(default_factory=list)
    preflight_gate_refs: list[str] = Field(default_factory=list)
    artifact_expectation_refs: list[str] = Field(default_factory=list)
    evidence_expectation_refs: list[str] = Field(default_factory=list)
    expected_artifacts: list[str] = Field(default_factory=list)
    decision_refs: list[str] = Field(min_length=1)
    evidence_refs: list[str] = Field(min_length=1)
    recovery_refs: list[str] = Field(min_length=1)
    provenance_refs: list[str] = Field(min_length=1)
    is_executable: bool = True
    qualification_ceiling: str
    final_domain_input_ready: bool = False
    execution_approved: bool = False

    @model_validator(mode="after")
    def validate_research_decision_node(self) -> ResearchDecisionTaskNodeModel:
        _require_non_empty(self.node_id, "node_id")
        _require_non_empty(self.node_type, "node_type")
        _require_non_empty(self.engine_family, "engine_family")
        _require_non_empty(self.owner_package, "owner_package")
        _require_non_empty(self.task_ref_id, "task_ref_id")
        _require_non_empty(self.task_ref_type, "task_ref_type")
        _require_non_empty(
            self.research_decision_package_ref,
            "research_decision_package_ref",
        )
        _require_non_empty(self.qualification_ceiling, "qualification_ceiling")
        _require_unique_refs(self.decision_refs, "decision_refs")
        _require_unique_refs(self.evidence_refs, "evidence_refs")
        _require_unique_refs(self.recovery_refs, "recovery_refs")
        _require_unique_refs(self.provenance_refs, "provenance_refs")
        if self.node_type == "engine_task_plan" and not self.is_executable:
            raise ValueError("engine_task_plan is_executable must remain true")
        if self.node_type != "engine_task_plan" and self.is_executable:
            raise ValueError("non-engine TaskGraph nodes cannot be executable")
        if self.final_domain_input_ready:
            raise ValueError("research decision task nodes cannot approve final inputs")
        if self.execution_approved:
            raise ValueError("research decision task nodes cannot approve execution")
        if self.node_type == "engine_task_plan":
            _require_non_empty(
                self.selected_workflow_ref,
                "selected_workflow_ref",
            )
            _require_non_empty(
                self.selected_workflow_type,
                "selected_workflow_type",
            )
            _require_non_empty(self.method_decision_ref, "method_decision_ref")
            _require_non_empty(self.modeling_decision_ref, "modeling_decision_ref")
            _require_non_empty_list(
                self.parameter_decision_set_refs,
                "parameter_decision_set_refs",
            )
            _require_non_empty_list(self.preflight_gate_refs, "preflight_gate_refs")
            _require_non_empty_list(
                self.artifact_expectation_refs,
                "artifact_expectation_refs",
            )
            _require_non_empty_list(
                self.evidence_expectation_refs,
                "evidence_expectation_refs",
            )
        return self


class DecisionAuthorityBindingModel(BaseModel):
    """Versioned content identity for one decision consumed by a TaskGraph."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_kind: Literal[
        "research_decision_package",
        "method_decision",
        "modeling_decision",
        "parameter_decision_set",
    ]
    decision_ref: str
    version: int = Field(ge=1)
    content_sha256: str

    @model_validator(mode="after")
    def validate_binding(self) -> DecisionAuthorityBindingModel:
        _require_non_empty(self.decision_ref, "decision_ref")
        _require_sha256(self.content_sha256, "content_sha256")
        return self


class ResearchDecisionTaskGraphModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = RESEARCH_DECISION_TASK_GRAPH_CONTRACT_VERSION
    task_graph_id: str
    campaign_ref: str
    research_decision_package_ref: str
    selected_workflow_ref: str
    selected_workflow_type: str
    source_package_sha256: str
    method_decision_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str] = Field(min_length=1)
    research_decision_package_version: int = Field(ge=1)
    research_decision_package_sha256: str
    method_decision_version: int = Field(ge=1)
    method_decision_sha256: str
    modeling_decision_version: int = Field(ge=1)
    modeling_decision_sha256: str
    parameter_decision_set_versions: list[int] = Field(min_length=1)
    parameter_decision_set_sha256: list[str] = Field(min_length=1)
    decision_authority_source: Literal["durable_authority", "fixture_projection"]
    decision_refs: list[str] = Field(min_length=1)
    evidence_refs: list[str] = Field(min_length=1)
    recovery_refs: list[str] = Field(min_length=1)
    provenance_refs: list[str] = Field(min_length=1)
    nodes: list[ResearchDecisionTaskNodeModel] = Field(min_length=1)
    edges: list[ResearchDecisionTaskEdgeModel] = Field(min_length=1)
    qualification_ceiling: str
    final_input_compilation_approved: bool = False
    execution_approved: bool = False
    graph_sha256: str

    @model_validator(mode="after")
    def validate_research_decision_graph(self) -> ResearchDecisionTaskGraphModel:
        if self.contract_version != RESEARCH_DECISION_TASK_GRAPH_CONTRACT_VERSION:
            raise ValueError("unsupported ResearchDecision TaskGraph contract_version")
        _require_non_empty(self.task_graph_id, "task_graph_id")
        _require_non_empty(self.campaign_ref, "campaign_ref")
        _require_non_empty(
            self.research_decision_package_ref,
            "research_decision_package_ref",
        )
        _require_non_empty(self.selected_workflow_ref, "selected_workflow_ref")
        _require_non_empty(self.selected_workflow_type, "selected_workflow_type")
        _require_sha256(self.source_package_sha256, "source_package_sha256")
        _require_non_empty(self.method_decision_ref, "method_decision_ref")
        _require_non_empty(self.modeling_decision_ref, "modeling_decision_ref")
        _require_unique_refs(
            self.parameter_decision_set_refs,
            "parameter_decision_set_refs",
        )
        _require_sha256(
            self.research_decision_package_sha256,
            "research_decision_package_sha256",
        )
        _require_sha256(self.method_decision_sha256, "method_decision_sha256")
        _require_sha256(self.modeling_decision_sha256, "modeling_decision_sha256")
        if len(self.parameter_decision_set_versions) != len(self.parameter_decision_set_sha256):
            raise ValueError("parameter decision authority version/hash counts must match")
        if any(version < 1 for version in self.parameter_decision_set_versions):
            raise ValueError("parameter decision authority versions must be positive")
        for digest in self.parameter_decision_set_sha256:
            _require_sha256(digest, "parameter_decision_set_sha256")
        _require_unique_refs(self.decision_refs, "decision_refs")
        _require_unique_refs(self.evidence_refs, "evidence_refs")
        _require_unique_refs(self.recovery_refs, "recovery_refs")
        _require_unique_refs(self.provenance_refs, "provenance_refs")
        _require_non_empty(self.qualification_ceiling, "qualification_ceiling")
        if self.final_input_compilation_approved:
            raise ValueError("ResearchDecision TaskGraph cannot approve final inputs")
        if self.execution_approved:
            raise ValueError("ResearchDecision TaskGraph cannot approve execution")
        ordered_node_ids = tuple(node.node_id for node in self.nodes)
        if ordered_node_ids != _TASK_NODE_SEQUENCE:
            raise ValueError("ResearchDecision TaskGraph nodes must match required plan")
        node_ids = set(ordered_node_ids)
        for node in self.nodes:
            if node.research_decision_package_ref != self.research_decision_package_ref:
                raise ValueError("TaskGraph node package refs must match the graph")
            if node.decision_refs != self.decision_refs:
                raise ValueError("TaskGraph node decision_refs must match the graph")
            if node.evidence_refs != self.evidence_refs:
                raise ValueError("TaskGraph node evidence_refs must match the graph")
            if node.recovery_refs != self.recovery_refs:
                raise ValueError("TaskGraph node recovery_refs must match the graph")
            if node.provenance_refs != self.provenance_refs:
                raise ValueError("TaskGraph node provenance_refs must match the graph")
            if node.qualification_ceiling != self.qualification_ceiling:
                raise ValueError("TaskGraph node qualification_ceiling must match the graph")
        edge_pairs: set[tuple[str, str]] = set()
        for edge in self.edges:
            if edge.source_node_id not in node_ids or edge.target_node_id not in node_ids:
                raise ValueError("ResearchDecision TaskGraph edges must reference known nodes")
            pair = (edge.source_node_id, edge.target_node_id)
            if pair in edge_pairs:
                raise ValueError("ResearchDecision TaskGraph edges must be unique")
            edge_pairs.add(pair)
        dependency_pairs = {
            (dependency, node.node_id) for node in self.nodes for dependency in node.depends_on
        }
        if edge_pairs != dependency_pairs:
            raise ValueError("ResearchDecision TaskGraph edges must match node dependencies")
        engine_nodes = [node for node in self.nodes if node.node_type == "engine_task_plan"]
        if len(engine_nodes) != 1:
            raise ValueError("ResearchDecision TaskGraph must include one engine_task_plan node")
        executable_nodes = [node for node in self.nodes if node.is_executable]
        if executable_nodes != engine_nodes:
            raise ValueError("only the engine_task_plan node may be executable")
        _require_sha256(self.graph_sha256, "graph_sha256")
        if self.graph_sha256 != _research_decision_graph_sha256(self):
            raise ValueError("ResearchDecision TaskGraph graph_sha256 does not match content")
        return self

    @property
    def graph_id(self) -> str:
        return self.task_graph_id

    def validate_source_binding(
        self,
        research_decision_package: object,
        campaign_spec: object,
    ) -> None:
        package = _revalidate_model(
            research_decision_package,
            "ResearchDecisionPackageModel",
        )
        campaign = _revalidate_model(campaign_spec, "CampaignSpecModel")
        if self.source_package_sha256 != _source_model_sha256(package):
            raise ValueError("TaskGraph source_package_sha256 does not match package")
        if self.research_decision_package_ref != _required_field_str(
            package, "research_decision_package_id"
        ):
            raise ValueError("TaskGraph package authority ref does not match package")
        _require_field_match(
            package,
            "research_decision_package_id",
            self.research_decision_package_ref,
        )
        _require_field_match(
            package,
            "selected_workflow_ref",
            self.selected_workflow_ref,
        )
        _require_field_match(
            package,
            "selected_workflow_type",
            self.selected_workflow_type,
        )
        if self.decision_refs != _decision_refs_from_package(package):
            raise ValueError("TaskGraph decision_refs do not match package")
        if self.method_decision_ref != _required_field_str(package, "method_decision_ref"):
            raise ValueError("TaskGraph method_decision_ref does not match package")
        if self.modeling_decision_ref != _required_field_str(package, "modeling_decision_ref"):
            raise ValueError("TaskGraph modeling_decision_ref does not match package")
        if self.parameter_decision_set_refs != _required_field_str_list(
            package, "parameter_decision_set_refs"
        ):
            raise ValueError("TaskGraph parameter_decision_set_refs do not match package")
        if self.evidence_refs != _evidence_refs_from_package(package):
            raise ValueError("TaskGraph evidence_refs do not match package")
        if self.recovery_refs != _required_field_str_list(package, "recovery_refs"):
            raise ValueError("TaskGraph recovery_refs do not match package")
        if self.provenance_refs != _required_field_str_list(package, "provenance_refs"):
            raise ValueError("TaskGraph provenance_refs do not match package")
        _require_field_match(
            campaign,
            "research_decision_package_ref",
            self.research_decision_package_ref,
        )
        _require_field_match(campaign, "campaign_id", self.campaign_ref)
        _require_field_match(campaign, "task_graph_ref", self.task_graph_id)
        domain_node = _campaign_domain_node(campaign)
        engine_node = next(node for node in self.nodes if node.is_executable)
        if engine_node.task_ref_id != _mapping_str(domain_node, "node_id"):
            raise ValueError("TaskGraph executable task ref does not match CampaignSpec")


class CampaignDagNodeState(StrEnum):
    PENDING = "pending"
    RUNNABLE = "runnable"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


class CampaignDagScheduleStatus(StrEnum):
    PENDING = "pending"
    RUNNABLE = "runnable"
    RUNNING = "running"
    COMPLETED = "completed"
    BLOCKED = "blocked"


class CampaignDagNodeSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    node_id: str
    engine_family: str
    owner_package: str
    node_type: str
    task_ref_id: str
    task_ref_type: str
    depends_on: tuple[str, ...] = Field(default_factory=tuple)
    resource_hints: dict[str, Any] = Field(default_factory=dict)
    evidence_output_refs: tuple[str, ...] = Field(default_factory=tuple)
    qualification_ceiling: str = "engineering_validation_only"
    final_domain_input_ready: bool = False
    execution_approved: bool = False

    @model_validator(mode="after")
    def validate_scheduler_node(self) -> CampaignDagNodeSpec:
        _require_non_empty(self.node_id, "node_id")
        _require_non_empty(self.engine_family, "engine_family")
        _require_non_empty(self.owner_package, "owner_package")
        _require_non_empty(self.node_type, "node_type")
        _require_non_empty(self.task_ref_id, "task_ref_id")
        _require_non_empty(self.task_ref_type, "task_ref_type")
        _require_non_empty(self.qualification_ceiling, "qualification_ceiling")
        if self.node_id in self.depends_on:
            raise ValueError("campaign DAG nodes cannot depend on themselves")
        if self.final_domain_input_ready:
            raise ValueError("campaign DAG scheduler cannot approve final inputs")
        if self.execution_approved:
            raise ValueError("campaign DAG scheduler cannot approve execution")
        return self

    def to_workflow_node(self) -> WorkflowNode:
        return WorkflowNode(
            node_id=self.node_id,
            task_ref=DomainRef(ref_id=self.task_ref_id, ref_type=self.task_ref_type),
            depends_on=list(self.depends_on),
        )


class CampaignDagNodeResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    node_id: str
    state: CampaignDagNodeState
    evidence_refs: tuple[str, ...] = Field(default_factory=tuple)
    task_id: str | None = None
    run_id: str | None = None
    attempt_id: str | None = None
    completion_receipt: CompletionOutputReceipt | dict[str, Any] | None = None
    snapshot_stale: bool = False
    freshness_status: str | None = None
    failure_class: str | None = None
    failure_message: str | None = None

    @model_validator(mode="after")
    def validate_node_result(self) -> CampaignDagNodeResult:
        _require_non_empty(self.node_id, "node_id")
        if self.state not in {
            CampaignDagNodeState.COMPLETED,
            CampaignDagNodeState.FAILED,
            CampaignDagNodeState.RUNNING,
        }:
            raise ValueError("campaign DAG node results must be completed, failed, or running")
        if self.state == CampaignDagNodeState.COMPLETED and not self.evidence_refs:
            raise ValueError("completed campaign DAG nodes require evidence_refs")
        if self.state == CampaignDagNodeState.FAILED:
            _require_non_empty(self.failure_class, "failure_class")
        return self


class CampaignDagScheduledNode(BaseModel):
    model_config = ConfigDict(frozen=True)

    node_id: str
    engine_family: str
    owner_package: str
    node_type: str
    task_ref_id: str
    task_ref_type: str
    depends_on: tuple[str, ...] = Field(default_factory=tuple)
    state: CampaignDagNodeState
    runnable_after: tuple[str, ...] = Field(default_factory=tuple)
    blocked_by: tuple[str, ...] = Field(default_factory=tuple)
    resource_hints: dict[str, Any] = Field(default_factory=dict)
    evidence_output_refs: tuple[str, ...] = Field(default_factory=tuple)
    produced_evidence_refs: tuple[str, ...] = Field(default_factory=tuple)
    failure_class: str | None = None
    failure_message: str | None = None
    qualification_ceiling: str = "engineering_validation_only"


class CampaignDagSchedule(BaseModel):
    model_config = ConfigDict(frozen=True)

    schedule_id: str
    graph_id: str
    nodes: tuple[CampaignDagScheduledNode, ...] = Field(min_length=1)
    edges: tuple[WorkflowEdge, ...] = Field(default_factory=tuple)
    execution_order: tuple[str, ...] = Field(min_length=1)
    runnable_node_ids: tuple[str, ...] = Field(default_factory=tuple)
    status: CampaignDagScheduleStatus
    blockers: tuple[str, ...] = Field(default_factory=tuple)
    qualification_ceiling: str = "engineering_validation_only"
    dispatch_approved: bool = False
    real_compute_approved: bool = False

    @model_validator(mode="after")
    def validate_schedule_boundaries(self) -> CampaignDagSchedule:
        if self.dispatch_approved:
            raise ValueError("campaign DAG schedule cannot approve dispatch")
        if self.real_compute_approved:
            raise ValueError("campaign DAG schedule cannot approve real compute")
        node_ids = {node.node_id for node in self.nodes}
        if set(self.execution_order) != node_ids:
            raise ValueError("execution_order must include every campaign DAG node")
        if any(node_id not in node_ids for node_id in self.runnable_node_ids):
            raise ValueError("runnable_node_ids must reference known nodes")
        for edge in self.edges:
            if edge.source_node_id not in node_ids or edge.target_node_id not in node_ids:
                raise ValueError("campaign DAG edges must reference known nodes")
        return self

    def to_workflow_graph(self) -> WorkflowGraph:
        node_by_id = {node.node_id: node for node in self.nodes}
        return WorkflowGraph(
            graph_id=self.graph_id,
            nodes=[
                WorkflowNode(
                    node_id=node_id,
                    task_ref=DomainRef(
                        ref_id=node_by_id[node_id].task_ref_id,
                        ref_type=node_by_id[node_id].task_ref_type,
                    ),
                    depends_on=list(node_by_id[node_id].depends_on),
                )
                for node_id in self.execution_order
            ],
            edges=list(self.edges),
        )


def schedule_multi_engine_campaign_dag(
    nodes: tuple[CampaignDagNodeSpec, ...] | list[CampaignDagNodeSpec],
    *,
    graph_id: str = "campaign-dag.multi-engine",
    schedule_id: str | None = None,
    results: tuple[CampaignDagNodeResult, ...] | list[CampaignDagNodeResult] = (),
) -> CampaignDagSchedule:
    if not nodes:
        raise ValueError("campaign DAG scheduler requires at least one node")
    node_by_id = _node_specs_by_id(nodes)
    result_by_id = _node_results_by_id(results, set(node_by_id))
    execution_order = _topological_node_order(node_by_id)
    scheduled_by_id: dict[str, CampaignDagScheduledNode] = {}

    for node_id in execution_order:
        spec = node_by_id[node_id]
        result = result_by_id.get(node_id)
        dependency_states = [scheduled_by_id[dependency] for dependency in spec.depends_on]
        blocking_dependencies = _blocking_dependencies(dependency_states)
        waiting_dependencies = _waiting_dependencies(dependency_states)
        if result is not None and blocking_dependencies:
            scheduled = _scheduled_blocked_node(spec, blocking_dependencies)
        elif result is not None and waiting_dependencies:
            scheduled = _scheduled_pending_node(spec, waiting_dependencies)
        elif result is not None:
            receipt_blockers = _completion_receipt_blockers(spec, result)
            if receipt_blockers:
                scheduled = _scheduled_blocked_node(spec, receipt_blockers)
            else:
                scheduled = _scheduled_node_from_result(spec, result)
        elif blocking_dependencies:
            scheduled = _scheduled_blocked_node(spec, blocking_dependencies)
        elif waiting_dependencies:
            scheduled = _scheduled_pending_node(spec, waiting_dependencies)
        else:
            scheduled = _scheduled_runnable_node(spec)
        scheduled_by_id[node_id] = scheduled

    scheduled_nodes = tuple(scheduled_by_id[node_id] for node_id in execution_order)
    runnable_node_ids = tuple(
        node.node_id for node in scheduled_nodes if node.state == CampaignDagNodeState.RUNNABLE
    )
    blockers = tuple(
        blocker
        for node in scheduled_nodes
        for blocker in (
            *node.blocked_by,
            *((_failure_blocker(node),) if node.state == CampaignDagNodeState.FAILED else ()),
        )
    )
    return CampaignDagSchedule(
        schedule_id=schedule_id or f"schedule.{graph_id}",
        graph_id=graph_id,
        nodes=scheduled_nodes,
        edges=_workflow_edges_for_node_specs(node_by_id, execution_order),
        execution_order=tuple(execution_order),
        runnable_node_ids=runnable_node_ids,
        status=_schedule_status(scheduled_nodes),
        blockers=tuple(dict.fromkeys(blockers)),
    )


def _completion_receipt_blockers(
    spec: CampaignDagNodeSpec,
    result: CampaignDagNodeResult,
) -> tuple[str, ...]:
    if result.state != CampaignDagNodeState.COMPLETED:
        return ()
    blockers = list(
        completion_receipt_blockers(
            {
                "state": result.state.value,
                "run_id": result.run_id,
                "attempt_id": result.attempt_id,
                "completion_receipt": result.completion_receipt,
                "produced_evidence_refs": result.evidence_refs,
                "snapshot_stale": result.snapshot_stale,
                "freshness_status": result.freshness_status,
            },
            dependency_task_id=result.task_id or spec.task_ref_id,
        )
    )
    if blockers or not spec.evidence_output_refs:
        return tuple(blockers)
    receipt = CompletionOutputReceipt.model_validate(result.completion_receipt)
    if not set(spec.evidence_output_refs).issubset(receipt.output_refs):
        blockers.append("dependency_completion_expected_outputs_missing")
    return tuple(dict.fromkeys(blockers))


def compile_research_decision_task_graph(
    research_decision_package: object,
    *,
    campaign_spec: object,
    decision_authority_bindings: Mapping[str, object] | None = None,
) -> ResearchDecisionTaskGraphModel:
    research_decision_package = _revalidate_model(
        research_decision_package,
        "ResearchDecisionPackageModel",
    )
    campaign_spec = _revalidate_model(campaign_spec, "CampaignSpecModel")
    package_id = _required_field_str(
        research_decision_package,
        "research_decision_package_id",
    )
    selected_workflow_ref = _required_field_str(
        research_decision_package,
        "selected_workflow_ref",
    )
    selected_workflow_type = _required_field_str(
        research_decision_package,
        "selected_workflow_type",
    )
    method_decision_ref = _required_field_str(
        research_decision_package,
        "method_decision_ref",
    )
    modeling_decision_ref = _required_field_str(
        research_decision_package,
        "modeling_decision_ref",
    )
    parameter_decision_set_refs = _required_field_str_list(
        research_decision_package,
        "parameter_decision_set_refs",
    )
    if "ResearchDecisionTaskGraphModel" not in _field_str_list(
        research_decision_package,
        "allowed_outputs",
    ):
        raise ValueError("ResearchDecisionPackage must be evidence-bound for TaskGraph")
    recovery_refs = _required_field_str_list(
        research_decision_package,
        "recovery_refs",
    )
    provenance_refs = _required_field_str_list(
        research_decision_package,
        "provenance_refs",
    )
    approval_refs = _field_str_list(
        research_decision_package,
        "approval_request_refs",
    )
    qualification_ceiling = _required_field_str(
        research_decision_package,
        "qualification_ceiling",
    )
    if _field_bool(research_decision_package, "final_input_compilation_approved"):
        raise ValueError("ResearchDecisionPackage cannot approve final input compilation")
    if _field_bool(research_decision_package, "execution_approved"):
        raise ValueError("ResearchDecisionPackage cannot approve execution")
    if not _field_bool(research_decision_package, "decision_approved_for_taskgraph"):
        raise ValueError("ResearchDecisionPackage is not approved for TaskGraph planning")
    decision_refs = _decision_refs_from_package(research_decision_package)
    authority_bindings = _decision_authority_bindings(
        research_decision_package,
        decision_authority_bindings,
    )
    evidence_refs = _evidence_refs_from_package(research_decision_package)

    _require_field_match(
        campaign_spec,
        "research_decision_package_ref",
        package_id,
    )
    _require_field_match(
        campaign_spec,
        "selected_workflow_ref",
        selected_workflow_ref,
    )
    _require_field_match(
        campaign_spec,
        "selected_workflow_type",
        selected_workflow_type,
    )
    domain_node = _campaign_domain_node(campaign_spec)

    domain_node_spec = _domain_node_spec(
        domain_node=domain_node,
        package_id=package_id,
        selected_workflow_ref=selected_workflow_ref,
        selected_workflow_type=selected_workflow_type,
        method_decision_ref=method_decision_ref,
        modeling_decision_ref=modeling_decision_ref,
        parameter_decision_set_refs=parameter_decision_set_refs,
        approval_refs=approval_refs,
        qualification_ceiling=qualification_ceiling,
    )
    engine_family, owner_package = _engine_binding_for_workflow_type(selected_workflow_type)
    graph_id = _required_field_str(campaign_spec, "task_graph_ref")
    campaign_id = _required_field_str(campaign_spec, "campaign_id")
    nodes = [
        ResearchDecisionTaskNodeModel(
            node_id="research_decision_package",
            node_type="research_decision_package",
            engine_family="campaign",
            owner_package="chem_compute_campaign",
            task_ref_id=package_id,
            task_ref_type="research_decision_package",
            research_decision_package_ref=package_id,
            decision_refs=decision_refs,
            evidence_refs=evidence_refs,
            recovery_refs=recovery_refs,
            provenance_refs=provenance_refs,
            is_executable=False,
            qualification_ceiling=qualification_ceiling,
        ),
        ResearchDecisionTaskNodeModel(
            node_id="preflight_gate",
            node_type="preflight_gate",
            engine_family="core",
            owner_package="chem_compute_core",
            task_ref_id=f"preflight.{package_id}",
            task_ref_type="preflight_gate",
            depends_on=["research_decision_package"],
            research_decision_package_ref=package_id,
            selected_workflow_ref=selected_workflow_ref,
            selected_workflow_type=selected_workflow_type,
            approval_refs=approval_refs,
            preflight_gate_refs=_mapping_str_list(
                domain_node_spec,
                "preflight_gate_refs",
            ),
            decision_refs=decision_refs,
            evidence_refs=evidence_refs,
            recovery_refs=recovery_refs,
            provenance_refs=provenance_refs,
            is_executable=False,
            qualification_ceiling=qualification_ceiling,
        ),
        ResearchDecisionTaskNodeModel(
            node_id="domain_task_plan",
            node_type="engine_task_plan",
            engine_family=engine_family,
            owner_package=owner_package,
            task_ref_id=_mapping_str(domain_node_spec, "node_id"),
            task_ref_type="domain_task_plan",
            depends_on=["preflight_gate"],
            research_decision_package_ref=package_id,
            selected_workflow_ref=selected_workflow_ref,
            selected_workflow_type=selected_workflow_type,
            method_decision_ref=method_decision_ref,
            modeling_decision_ref=modeling_decision_ref,
            parameter_decision_set_refs=parameter_decision_set_refs,
            approval_refs=approval_refs,
            preflight_gate_refs=_mapping_str_list(
                domain_node_spec,
                "preflight_gate_refs",
            ),
            artifact_expectation_refs=_mapping_str_list(
                domain_node_spec,
                "artifact_expectation_refs",
            ),
            evidence_expectation_refs=_mapping_str_list(
                domain_node_spec,
                "evidence_expectation_refs",
            ),
            expected_artifacts=_mapping_str_list(domain_node_spec, "expected_artifacts"),
            decision_refs=decision_refs,
            evidence_refs=evidence_refs,
            recovery_refs=recovery_refs,
            provenance_refs=provenance_refs,
            qualification_ceiling=qualification_ceiling,
        ),
        ResearchDecisionTaskNodeModel(
            node_id="artifact_evidence_plan",
            node_type="artifact_evidence_plan",
            engine_family="core",
            owner_package="chem_compute_core",
            task_ref_id=f"artifact-evidence.{package_id}",
            task_ref_type="artifact_evidence_plan",
            depends_on=["domain_task_plan"],
            research_decision_package_ref=package_id,
            selected_workflow_ref=selected_workflow_ref,
            selected_workflow_type=selected_workflow_type,
            artifact_expectation_refs=_mapping_str_list(
                domain_node_spec,
                "artifact_expectation_refs",
            ),
            evidence_expectation_refs=_mapping_str_list(
                domain_node_spec,
                "evidence_expectation_refs",
            ),
            decision_refs=decision_refs,
            evidence_refs=evidence_refs,
            recovery_refs=recovery_refs,
            provenance_refs=provenance_refs,
            is_executable=False,
            qualification_ceiling=qualification_ceiling,
        ),
        ResearchDecisionTaskNodeModel(
            node_id="qualification_boundary",
            node_type="qualification_boundary",
            engine_family="knowledge",
            owner_package="chem_compute_knowledge",
            task_ref_id=f"qualification.{package_id}",
            task_ref_type="qualification_boundary",
            depends_on=["artifact_evidence_plan"],
            research_decision_package_ref=package_id,
            selected_workflow_ref=selected_workflow_ref,
            selected_workflow_type=selected_workflow_type,
            evidence_expectation_refs=_mapping_str_list(
                domain_node_spec,
                "evidence_expectation_refs",
            ),
            decision_refs=decision_refs,
            evidence_refs=evidence_refs,
            recovery_refs=recovery_refs,
            provenance_refs=provenance_refs,
            is_executable=False,
            qualification_ceiling=qualification_ceiling,
        ),
    ]
    edges = [
        ResearchDecisionTaskEdgeModel(
            source_node_id="research_decision_package",
            target_node_id="preflight_gate",
            relation="decision_package_to_preflight",
            artifact_or_evidence_role="decision_and_evidence_admission",
            readiness_condition="source_package_and_evidence_binding_validated",
            invalidation_condition="source_package_or_evidence_authority_changed",
        ),
        ResearchDecisionTaskEdgeModel(
            source_node_id="preflight_gate",
            target_node_id="domain_task_plan",
            relation="preflight_to_domain_task",
            artifact_or_evidence_role="preflight_gate_results",
            readiness_condition="all_preflight_gates_passed",
            invalidation_condition="preflight_gate_or_authorization_changed",
        ),
        ResearchDecisionTaskEdgeModel(
            source_node_id="domain_task_plan",
            target_node_id="artifact_evidence_plan",
            relation="domain_task_to_artifact_evidence_expectations",
            artifact_or_evidence_role="domain_artifact_and_evidence_expectations",
            readiness_condition="domain_task_result_refs_available",
            invalidation_condition="domain_task_inputs_or_results_changed",
        ),
        ResearchDecisionTaskEdgeModel(
            source_node_id="artifact_evidence_plan",
            target_node_id="qualification_boundary",
            relation="artifact_evidence_to_qualification_boundary",
            artifact_or_evidence_role="qualification_evidence",
            readiness_condition="artifact_evidence_and_provenance_verified",
            invalidation_condition="artifact_evidence_or_provenance_changed",
        ),
    ]
    graph_payload: dict[str, object] = {
        "contract_version": RESEARCH_DECISION_TASK_GRAPH_CONTRACT_VERSION,
        "task_graph_id": graph_id,
        "campaign_ref": campaign_id,
        "research_decision_package_ref": package_id,
        "selected_workflow_ref": selected_workflow_ref,
        "selected_workflow_type": selected_workflow_type,
        "source_package_sha256": _source_model_sha256(research_decision_package),
        "method_decision_ref": method_decision_ref,
        "modeling_decision_ref": modeling_decision_ref,
        "parameter_decision_set_refs": parameter_decision_set_refs,
        "research_decision_package_version": authority_bindings[
            "research_decision_package"
        ].version,
        "research_decision_package_sha256": authority_bindings[
            "research_decision_package"
        ].content_sha256,
        "method_decision_version": authority_bindings["method_decision"].version,
        "method_decision_sha256": authority_bindings["method_decision"].content_sha256,
        "modeling_decision_version": authority_bindings["modeling_decision"].version,
        "modeling_decision_sha256": authority_bindings["modeling_decision"].content_sha256,
        "parameter_decision_set_versions": [
            binding.version for binding in authority_bindings["parameter_decision_sets"]
        ],
        "parameter_decision_set_sha256": [
            binding.content_sha256 for binding in authority_bindings["parameter_decision_sets"]
        ],
        "decision_authority_source": authority_bindings["source"],
        "decision_refs": decision_refs,
        "evidence_refs": evidence_refs,
        "recovery_refs": recovery_refs,
        "provenance_refs": provenance_refs,
        "nodes": [node.model_dump(mode="json") for node in nodes],
        "edges": [edge.model_dump(mode="json") for edge in edges],
        "qualification_ceiling": qualification_ceiling,
        "final_input_compilation_approved": False,
        "execution_approved": False,
    }
    return ResearchDecisionTaskGraphModel.model_validate(
        graph_payload | {"graph_sha256": _canonical_sha256(graph_payload)}
    )


def _revalidate_model(source: object, model_name: str) -> object:
    model_dump = getattr(source, "model_dump", None)
    model_validate = getattr(type(source), "model_validate", None)
    if not callable(model_dump) or not callable(model_validate):
        raise ValueError(f"{model_name} must be a validated model")
    return model_validate(model_dump(mode="python"))


def _decision_refs_from_package(package: object) -> list[str]:
    return _unique_refs(
        [
            _required_field_str(package, "research_question_ref"),
            _required_field_str(package, "context_package_ref"),
            _required_field_str(package, "candidate_workflow_set_ref"),
            _required_field_str(package, "score_matrix_ref"),
            _required_field_str(package, "selected_workflow_ref"),
            _required_field_str(package, "method_decision_ref"),
            _required_field_str(package, "modeling_decision_ref"),
            *_required_field_str_list(package, "parameter_decision_set_refs"),
            *_field_str_list(package, "approval_request_refs"),
        ]
    )


def _decision_authority_bindings(
    package: object,
    provided: Mapping[str, object] | None,
) -> dict[str, Any]:
    package_ref = _required_field_str(package, "research_decision_package_id")
    method_ref = _required_field_str(package, "method_decision_ref")
    modeling_ref = _required_field_str(package, "modeling_decision_ref")
    parameter_refs = _required_field_str_list(package, "parameter_decision_set_refs")
    expected_refs = {
        "research_decision_package": package_ref,
        "method_decision": method_ref,
        "modeling_decision": modeling_ref,
    }

    if provided is None:
        source_hash = _source_model_sha256(package)
        return {
            "research_decision_package": DecisionAuthorityBindingModel(
                decision_kind="research_decision_package",
                decision_ref=package_ref,
                version=1,
                content_sha256=_decision_projection_sha256(
                    "research_decision_package", package_ref, source_hash
                ),
            ),
            "method_decision": DecisionAuthorityBindingModel(
                decision_kind="method_decision",
                decision_ref=method_ref,
                version=1,
                content_sha256=_decision_projection_sha256(
                    "method_decision", method_ref, source_hash
                ),
            ),
            "modeling_decision": DecisionAuthorityBindingModel(
                decision_kind="modeling_decision",
                decision_ref=modeling_ref,
                version=1,
                content_sha256=_decision_projection_sha256(
                    "modeling_decision", modeling_ref, source_hash
                ),
            ),
            "parameter_decision_sets": [
                DecisionAuthorityBindingModel(
                    decision_kind="parameter_decision_set",
                    decision_ref=ref,
                    version=1,
                    content_sha256=_decision_projection_sha256(
                        "parameter_decision_set", ref, source_hash
                    ),
                )
                for ref in parameter_refs
            ],
            "source": "fixture_projection",
        }

    bindings: dict[str, Any] = {}
    for key in ("research_decision_package", "method_decision", "modeling_decision"):
        value = provided.get(key)
        if isinstance(value, DecisionAuthorityBindingModel):
            binding = value
        elif isinstance(value, Mapping):
            binding = DecisionAuthorityBindingModel.model_validate(value)
        else:
            raise ValueError(f"decision_authority_bindings.{key} is required")
        if binding.decision_kind != key or binding.decision_ref != expected_refs[key]:
            raise ValueError(f"decision authority binding does not match {key}")
        bindings[key] = binding

    values = provided.get("parameter_decision_sets")
    if not isinstance(values, (list, tuple)) or len(values) != len(parameter_refs):
        raise ValueError("decision_authority_bindings.parameter_decision_sets count mismatch")
    parameter_bindings = []
    for expected_ref, value in zip(parameter_refs, values, strict=True):
        if isinstance(value, DecisionAuthorityBindingModel):
            binding = value
        elif isinstance(value, Mapping):
            binding = DecisionAuthorityBindingModel.model_validate(value)
        else:
            raise ValueError("parameter decision authority binding is malformed")
        if (
            binding.decision_kind != "parameter_decision_set"
            or binding.decision_ref != expected_ref
        ):
            raise ValueError("parameter decision authority binding does not match package")
        parameter_bindings.append(binding)
    bindings["parameter_decision_sets"] = parameter_bindings
    bindings["source"] = "durable_authority"
    return bindings


def _decision_projection_sha256(kind: str, decision_ref: str, source_hash: str) -> str:
    return _canonical_sha256(
        {
            "authority_projection": True,
            "decision_kind": kind,
            "decision_ref": decision_ref,
            "source_package_sha256": source_hash,
            "version": 1,
        }
    )


def _evidence_refs_from_package(package: object) -> list[str]:
    return _unique_refs(
        [
            _required_field_str(package, "evidence_binding_ref"),
            *_required_field_str_list(package, "source_route_refs"),
            *_required_field_str_list(package, "captured_source_refs"),
            *_required_field_str_list(package, "decision_source_refs"),
            *_required_field_str_list(package, "evidence_package_refs"),
            *_required_field_str_list(package, "evidence_record_refs"),
            _required_field_str(package, "claim_qualification_ref"),
        ]
    )


def _require_field_match(
    source: object,
    field_name: str,
    expected_value: str,
) -> None:
    if _required_field_str(source, field_name) != expected_value:
        raise ValueError(f"{field_name} must match ResearchDecisionPackage")


def _campaign_domain_node(campaign_spec: object) -> Mapping[str, object]:
    domain_nodes = _field(campaign_spec, "domain_nodes")
    if (
        not isinstance(domain_nodes, list)
        or len(domain_nodes) != 1
        or not isinstance(domain_nodes[0], Mapping)
    ):
        raise ValueError("CampaignSpecModel must contain one domain node")
    return domain_nodes[0]


def _domain_node_spec(
    *,
    domain_node: Mapping[str, object],
    package_id: str,
    selected_workflow_ref: str,
    selected_workflow_type: str,
    method_decision_ref: str,
    modeling_decision_ref: str,
    parameter_decision_set_refs: list[str],
    approval_refs: list[str],
    qualification_ceiling: str,
) -> dict[str, object]:
    spec = dict(domain_node)
    _require_mapping_match(
        spec,
        "research_decision_package_ref",
        package_id,
    )
    _require_mapping_match(spec, "selected_workflow_ref", selected_workflow_ref)
    _require_mapping_match(spec, "selected_workflow_type", selected_workflow_type)
    _require_mapping_match(spec, "method_decision_ref", method_decision_ref)
    _require_mapping_match(spec, "modeling_decision_ref", modeling_decision_ref)
    if _mapping_str_list(spec, "parameter_decision_set_refs") != parameter_decision_set_refs:
        raise ValueError("parameter_decision_set_refs must match ResearchDecisionPackage")
    if _mapping_str_list(spec, "approval_refs") != approval_refs:
        raise ValueError("approval_refs must match ResearchDecisionPackage")
    if _mapping_str(spec, "qualification_ceiling") != qualification_ceiling:
        raise ValueError("qualification_ceiling must match ResearchDecisionPackage")
    return spec


def _engine_binding_for_workflow_type(workflow_type: str) -> tuple[str, str]:
    if workflow_type.startswith("vasp_"):
        return "vasp", "chem_compute_vasp"
    if workflow_type.startswith("gaussian_"):
        return "gaussian", "chem_compute_gaussian"
    if workflow_type.startswith("md_"):
        return "md", "chem_compute_md"
    if workflow_type.startswith("ml_"):
        return "ml", "chem_compute_ml"
    if workflow_type == "literature_only_review":
        return "literature", "chem_compute_lit"
    if workflow_type == "structure_preview_only":
        return "structure_preview", "chem_compute_campaign"
    if workflow_type == "cross_domain_validation":
        return "cross_engine", "chem_compute_campaign"
    return "campaign", "chem_compute_campaign"


def _node_specs_by_id(
    nodes: tuple[CampaignDagNodeSpec, ...] | list[CampaignDagNodeSpec],
) -> dict[str, CampaignDagNodeSpec]:
    node_by_id: dict[str, CampaignDagNodeSpec] = {}
    for node in nodes:
        if node.node_id in node_by_id:
            raise ValueError("campaign DAG node ids must be unique")
        node_by_id[node.node_id] = node
    for node in nodes:
        for dependency in node.depends_on:
            if dependency not in node_by_id:
                raise ValueError(
                    f"campaign DAG node {node.node_id!r} has unknown dependency {dependency!r}"
                )
    return node_by_id


def _node_results_by_id(
    results: tuple[CampaignDagNodeResult, ...] | list[CampaignDagNodeResult],
    node_ids: set[str],
) -> dict[str, CampaignDagNodeResult]:
    result_by_id: dict[str, CampaignDagNodeResult] = {}
    for result in results:
        if result.node_id not in node_ids:
            raise ValueError("campaign DAG results must reference known nodes")
        if result.node_id in result_by_id:
            raise ValueError("campaign DAG node results must be unique")
        result_by_id[result.node_id] = result
    return result_by_id


def _topological_node_order(node_by_id: Mapping[str, CampaignDagNodeSpec]) -> list[str]:
    pending_dependencies = {node_id: set(spec.depends_on) for node_id, spec in node_by_id.items()}
    ready = sorted(
        node_id for node_id, dependencies in pending_dependencies.items() if not dependencies
    )
    ordered: list[str] = []
    while ready:
        node_id = ready.pop(0)
        ordered.append(node_id)
        for candidate_id in sorted(pending_dependencies):
            dependencies = pending_dependencies[candidate_id]
            if node_id in dependencies:
                dependencies.remove(node_id)
                if not dependencies and candidate_id not in ordered and candidate_id not in ready:
                    ready.append(candidate_id)
                    ready.sort()
    if len(ordered) != len(node_by_id):
        raise ValueError("campaign DAG dependency graph contains a cycle")
    return ordered


def _workflow_edges_for_node_specs(
    node_by_id: Mapping[str, CampaignDagNodeSpec],
    execution_order: list[str],
) -> tuple[WorkflowEdge, ...]:
    edges: list[WorkflowEdge] = []
    for node_id in execution_order:
        for dependency in node_by_id[node_id].depends_on:
            edges.append(
                WorkflowEdge(
                    source_node_id=dependency,
                    target_node_id=node_id,
                    relation="dependency_ready",
                )
            )
    return tuple(edges)


def _blocking_dependencies(
    dependency_states: list[CampaignDagScheduledNode],
) -> tuple[str, ...]:
    blockers: list[str] = []
    for dependency in dependency_states:
        if dependency.state == CampaignDagNodeState.FAILED:
            blockers.append(_failure_blocker(dependency))
        elif dependency.state == CampaignDagNodeState.BLOCKED:
            blockers.append(f"{dependency.node_id}:blocked")
            blockers.extend(dependency.blocked_by)
    return tuple(dict.fromkeys(blockers))


def _waiting_dependencies(
    dependency_states: list[CampaignDagScheduledNode],
) -> tuple[str, ...]:
    return tuple(
        dependency.node_id
        for dependency in dependency_states
        if dependency.state
        in {
            CampaignDagNodeState.PENDING,
            CampaignDagNodeState.RUNNABLE,
            CampaignDagNodeState.RUNNING,
        }
    )


def _scheduled_node_from_result(
    spec: CampaignDagNodeSpec,
    result: CampaignDagNodeResult,
) -> CampaignDagScheduledNode:
    return CampaignDagScheduledNode(
        node_id=spec.node_id,
        engine_family=spec.engine_family,
        owner_package=spec.owner_package,
        node_type=spec.node_type,
        task_ref_id=spec.task_ref_id,
        task_ref_type=spec.task_ref_type,
        depends_on=spec.depends_on,
        state=result.state,
        resource_hints=dict(spec.resource_hints),
        evidence_output_refs=spec.evidence_output_refs,
        produced_evidence_refs=result.evidence_refs,
        failure_class=result.failure_class,
        failure_message=result.failure_message,
        qualification_ceiling=spec.qualification_ceiling,
    )


def _scheduled_blocked_node(
    spec: CampaignDagNodeSpec,
    blockers: tuple[str, ...],
) -> CampaignDagScheduledNode:
    return CampaignDagScheduledNode(
        node_id=spec.node_id,
        engine_family=spec.engine_family,
        owner_package=spec.owner_package,
        node_type=spec.node_type,
        task_ref_id=spec.task_ref_id,
        task_ref_type=spec.task_ref_type,
        depends_on=spec.depends_on,
        state=CampaignDagNodeState.BLOCKED,
        blocked_by=blockers,
        resource_hints=dict(spec.resource_hints),
        evidence_output_refs=spec.evidence_output_refs,
        qualification_ceiling=spec.qualification_ceiling,
    )


def _scheduled_pending_node(
    spec: CampaignDagNodeSpec,
    waiting_dependencies: tuple[str, ...],
) -> CampaignDagScheduledNode:
    return CampaignDagScheduledNode(
        node_id=spec.node_id,
        engine_family=spec.engine_family,
        owner_package=spec.owner_package,
        node_type=spec.node_type,
        task_ref_id=spec.task_ref_id,
        task_ref_type=spec.task_ref_type,
        depends_on=spec.depends_on,
        state=CampaignDagNodeState.PENDING,
        runnable_after=waiting_dependencies,
        resource_hints=dict(spec.resource_hints),
        evidence_output_refs=spec.evidence_output_refs,
        qualification_ceiling=spec.qualification_ceiling,
    )


def _scheduled_runnable_node(spec: CampaignDagNodeSpec) -> CampaignDagScheduledNode:
    return CampaignDagScheduledNode(
        node_id=spec.node_id,
        engine_family=spec.engine_family,
        owner_package=spec.owner_package,
        node_type=spec.node_type,
        task_ref_id=spec.task_ref_id,
        task_ref_type=spec.task_ref_type,
        depends_on=spec.depends_on,
        state=CampaignDagNodeState.RUNNABLE,
        resource_hints=dict(spec.resource_hints),
        evidence_output_refs=spec.evidence_output_refs,
        qualification_ceiling=spec.qualification_ceiling,
    )


def _failure_blocker(node: CampaignDagScheduledNode) -> str:
    return f"{node.node_id}:failed:{node.failure_class or 'unknown_failure'}"


def _schedule_status(
    scheduled_nodes: tuple[CampaignDagScheduledNode, ...],
) -> CampaignDagScheduleStatus:
    states = {node.state for node in scheduled_nodes}
    if CampaignDagNodeState.BLOCKED in states or CampaignDagNodeState.FAILED in states:
        return CampaignDagScheduleStatus.BLOCKED
    if states == {CampaignDagNodeState.COMPLETED}:
        return CampaignDagScheduleStatus.COMPLETED
    if CampaignDagNodeState.RUNNING in states:
        return CampaignDagScheduleStatus.RUNNING
    if CampaignDagNodeState.RUNNABLE in states:
        return CampaignDagScheduleStatus.RUNNABLE
    return CampaignDagScheduleStatus.PENDING


def _field(source: object, field_name: str) -> object:
    if isinstance(source, Mapping):
        return source.get(field_name)
    return getattr(source, field_name, None)


def _required_field_str(source: object, field_name: str) -> str:
    return _coerce_required_str(_field(source, field_name), field_name)


def _field_bool(source: object, field_name: str) -> bool:
    value = _field(source, field_name)
    if value is None:
        return False
    if not isinstance(value, bool):
        raise ValueError(f"{field_name} must be a boolean")
    return value


def _required_field_str_list(source: object, field_name: str) -> list[str]:
    return _coerce_required_str_list(_field(source, field_name), field_name)


def _field_str_list(source: object, field_name: str) -> list[str]:
    value = _field(source, field_name)
    if value is None:
        return []
    return _coerce_str_list(value, field_name)


def _mapping_str(mapping: Mapping[str, object], field_name: str) -> str:
    return _coerce_required_str(mapping.get(field_name), field_name)


def _mapping_str_list(mapping: Mapping[str, object], field_name: str) -> list[str]:
    return _coerce_required_str_list(mapping.get(field_name), field_name)


def _require_mapping_match(
    mapping: Mapping[str, object],
    field_name: str,
    expected_value: str,
) -> None:
    actual_value = _mapping_str(mapping, field_name)
    if actual_value != expected_value:
        raise ValueError(f"{field_name} must match ResearchDecisionPackage")


def _require_non_empty(value: str | None, field_name: str) -> None:
    _coerce_required_str(value, field_name)


def _require_non_empty_list(values: list[str], field_name: str) -> None:
    _coerce_required_str_list(values, field_name)


def _coerce_required_str(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value


def _coerce_required_str_list(value: object, field_name: str) -> list[str]:
    values = _coerce_str_list(value, field_name)
    if not values:
        raise ValueError(f"{field_name} must be a non-empty list")
    return values


def _coerce_str_list(value: object, field_name: str) -> list[str]:
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        raise ValueError(f"{field_name} must be a list of non-empty strings")
    return list(value)


def _unique_refs(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _require_unique_refs(values: list[str], field_name: str) -> None:
    _require_non_empty_list(values, field_name)
    if len(values) != len(set(values)):
        raise ValueError(f"{field_name} must not contain duplicate refs")


def _require_sha256(value: str, field_name: str) -> None:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{field_name} must be a lowercase SHA-256 digest")


def _source_model_sha256(source: object) -> str:
    model_dump = getattr(source, "model_dump", None)
    if not callable(model_dump):
        raise ValueError("ResearchDecisionPackage must support canonical serialization")
    payload = model_dump(mode="json")
    if not isinstance(payload, Mapping):
        raise ValueError("ResearchDecisionPackage canonical payload must be a mapping")
    return _canonical_sha256(payload)


def _research_decision_graph_sha256(graph: ResearchDecisionTaskGraphModel) -> str:
    return _canonical_sha256(graph.model_dump(mode="json", exclude={"graph_sha256"}))


def _canonical_sha256(payload: Mapping[str, object]) -> str:
    canonical = json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return sha256(canonical).hexdigest()


__all__ = [
    "RESEARCH_DECISION_TASK_GRAPH_CONTRACT_VERSION",
    "CampaignDagNodeResult",
    "CampaignDagNodeSpec",
    "CampaignDagNodeState",
    "CampaignDagSchedule",
    "CampaignDagScheduleStatus",
    "CampaignDagScheduledNode",
    "DecisionAuthorityBindingModel",
    "ResearchDecisionTaskEdgeModel",
    "ResearchDecisionTaskGraphModel",
    "ResearchDecisionTaskNodeModel",
    "TaskGraphModel",
    "TaskNodeModel",
    "compile_research_decision_task_graph",
    "schedule_multi_engine_campaign_dag",
]
