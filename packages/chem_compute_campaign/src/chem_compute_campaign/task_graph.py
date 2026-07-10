from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from chem_compute_core.contracts import DomainRef, WorkflowEdge, WorkflowGraph, WorkflowNode
from chem_compute_core.models_state import TaskGraphModel, TaskNodeModel
from pydantic import BaseModel, ConfigDict, Field, model_validator

_TASK_NODE_SEQUENCE: Final = (
    "research_decision_package",
    "preflight_gate",
    "domain_task_plan",
    "artifact_evidence_plan",
    "qualification_boundary",
)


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

    def to_workflow_node(self) -> WorkflowNode:
        return WorkflowNode(
            node_id=self.node_id,
            task_ref=DomainRef(ref_id=self.task_ref_id, ref_type=self.task_ref_type),
            depends_on=self.depends_on,
        )


class ResearchDecisionTaskGraphModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    task_graph_id: str
    campaign_ref: str
    research_decision_package_ref: str
    selected_workflow_ref: str
    selected_workflow_type: str
    nodes: list[ResearchDecisionTaskNodeModel] = Field(min_length=1)
    edges: list[WorkflowEdge] = Field(default_factory=list)
    qualification_ceiling: str
    final_input_compilation_approved: bool = False
    execution_approved: bool = False

    @model_validator(mode="after")
    def validate_research_decision_graph(self) -> ResearchDecisionTaskGraphModel:
        _require_non_empty(self.task_graph_id, "task_graph_id")
        _require_non_empty(self.campaign_ref, "campaign_ref")
        _require_non_empty(
            self.research_decision_package_ref,
            "research_decision_package_ref",
        )
        _require_non_empty(self.selected_workflow_ref, "selected_workflow_ref")
        _require_non_empty(self.selected_workflow_type, "selected_workflow_type")
        _require_non_empty(self.qualification_ceiling, "qualification_ceiling")
        if self.final_input_compilation_approved:
            raise ValueError("ResearchDecision TaskGraph cannot approve final inputs")
        if self.execution_approved:
            raise ValueError("ResearchDecision TaskGraph cannot approve execution")
        node_ids = {node.node_id for node in self.nodes}
        if node_ids != set(_TASK_NODE_SEQUENCE):
            raise ValueError("ResearchDecision TaskGraph nodes must match required plan")
        for edge in self.edges:
            if edge.source_node_id not in node_ids or edge.target_node_id not in node_ids:
                raise ValueError("ResearchDecision TaskGraph edges must reference known nodes")
        engine_nodes = [node for node in self.nodes if node.node_type == "engine_task_plan"]
        if len(engine_nodes) != 1:
            raise ValueError("ResearchDecision TaskGraph must include one engine_task_plan node")
        return self

    def to_workflow_graph(self) -> WorkflowGraph:
        ordered_nodes = sorted(
            self.nodes,
            key=lambda node: _TASK_NODE_SEQUENCE.index(node.node_id),
        )
        return WorkflowGraph(
            graph_id=self.task_graph_id,
            nodes=[node.to_workflow_node() for node in ordered_nodes],
            edges=self.edges,
        )


def compile_research_decision_task_graph(
    research_decision_package: object,
    *,
    task_graph_id: str | None = None,
    campaign_ref: str | None = None,
    domain_node: Mapping[str, object] | None = None,
) -> ResearchDecisionTaskGraphModel:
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
    engine_family, owner_package = _engine_binding_for_workflow_type(
        selected_workflow_type
    )
    graph_id = task_graph_id or f"task-graph.{package_id}"
    campaign_id = campaign_ref or f"campaign.{package_id}"
    nodes = [
        ResearchDecisionTaskNodeModel(
            node_id="research_decision_package",
            node_type="research_decision_package",
            engine_family="campaign",
            owner_package="chem_compute_campaign",
            task_ref_id=package_id,
            task_ref_type="research_decision_package",
            research_decision_package_ref=package_id,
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
            qualification_ceiling=qualification_ceiling,
        ),
    ]
    edges = [
        WorkflowEdge(
            source_node_id="research_decision_package",
            target_node_id="preflight_gate",
            relation="decision_package_to_preflight",
        ),
        WorkflowEdge(
            source_node_id="preflight_gate",
            target_node_id="domain_task_plan",
            relation="preflight_to_domain_task",
        ),
        WorkflowEdge(
            source_node_id="domain_task_plan",
            target_node_id="artifact_evidence_plan",
            relation="domain_task_to_artifact_evidence_expectations",
        ),
        WorkflowEdge(
            source_node_id="artifact_evidence_plan",
            target_node_id="qualification_boundary",
            relation="artifact_evidence_to_qualification_boundary",
        ),
    ]
    return ResearchDecisionTaskGraphModel(
        task_graph_id=graph_id,
        campaign_ref=campaign_id,
        research_decision_package_ref=package_id,
        selected_workflow_ref=selected_workflow_ref,
        selected_workflow_type=selected_workflow_type,
        nodes=nodes,
        edges=edges,
        qualification_ceiling=qualification_ceiling,
    )


def _domain_node_spec(
    *,
    domain_node: Mapping[str, object] | None,
    package_id: str,
    selected_workflow_ref: str,
    selected_workflow_type: str,
    method_decision_ref: str,
    modeling_decision_ref: str,
    parameter_decision_set_refs: list[str],
    approval_refs: list[str],
    qualification_ceiling: str,
) -> dict[str, object]:
    if domain_node is None:
        return {
            "node_id": f"domain-node.{selected_workflow_ref}",
            "research_decision_package_ref": package_id,
            "selected_workflow_ref": selected_workflow_ref,
            "selected_workflow_type": selected_workflow_type,
            "method_decision_ref": method_decision_ref,
            "modeling_decision_ref": modeling_decision_ref,
            "parameter_decision_set_refs": parameter_decision_set_refs,
            "approval_refs": approval_refs,
            "preflight_gate_refs": [
                f"schema_gate.{package_id}",
                f"compute_authorization_gate.{package_id}",
                f"resource_budget_gate.{package_id}",
                f"artifact_destination_gate.{package_id}",
            ],
            "expected_artifacts": [
                "input_bundle_manifest",
                "raw_output_artifact_refs",
                "parsed_result_refs",
            ],
            "artifact_expectation_refs": [f"artifact.expectation.{package_id}"],
            "evidence_expectation_refs": [f"evidence.expectation.{package_id}"],
            "qualification_ceiling": qualification_ceiling,
        }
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


__all__ = [
    "ResearchDecisionTaskGraphModel",
    "ResearchDecisionTaskNodeModel",
    "TaskGraphModel",
    "TaskNodeModel",
    "compile_research_decision_task_graph",
]
