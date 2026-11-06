from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from chem_compute_vasp.structure_review_lifecycle import (
    VaspStructureReviewDecision,
    VaspStructureReviewTaskContext,
    derive_vasp_structure_review_decision,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_campaign.research_decision import (
    CampaignSpecModel,
    MethodModelingParameterDecisionModel,
    ResearchDecisionPackageModel,
)
from chem_compute_campaign.task_graph import ResearchDecisionTaskGraphModel
from chem_compute_core import DomainRef, StructureReviewImageSource, canonical_model_sha256
from chem_compute_vasp import (
    VaspInputPreviewReceipt,
    VaspInputPreviewRequest,
    VaspTaskFamilyDecision,
    compile_vasp_input_preview,
)


class VaspPreviewBridgeRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: str
    research_decision_package: ResearchDecisionPackageModel
    campaign_spec: CampaignSpecModel
    task_graph: ResearchDecisionTaskGraphModel
    method_modeling_parameter_decision: MethodModelingParameterDecisionModel
    task_family_decision: VaspTaskFamilyDecision
    authorization_ticket_ref: str
    periodic_structure_ref: str
    task_node_ref: str | None = None
    source_refs: list[str] = Field(default_factory=list)
    operator_ref: str | None = None

    @model_validator(mode="after")
    def validate_bridge_request(self) -> VaspPreviewBridgeRequest:
        _validate_bridge_request(self)
        return self


class VaspPreviewReadinessGateRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    bridge_request: VaspPreviewBridgeRequest
    task_center_readiness: Any

    @model_validator(mode="after")
    def validate_readiness_gate(self) -> VaspPreviewReadinessGateRequest:
        _validate_task_center_readiness(self)
        return self


def _validate_bridge_request(request: VaspPreviewBridgeRequest) -> None:
    ResearchDecisionPackageModel.model_validate(
        request.research_decision_package.model_dump(mode="python")
    )
    ResearchDecisionTaskGraphModel.model_validate(request.task_graph.model_dump(mode="python"))
    MethodModelingParameterDecisionModel.model_validate(
        request.method_modeling_parameter_decision.model_dump(mode="python")
    )
    _require_non_empty(request.request_id, "request_id")
    _require_non_empty(request.authorization_ticket_ref, "authorization_ticket_ref")
    _require_non_empty(request.periodic_structure_ref, "periodic_structure_ref")
    if not request.research_decision_package.decision_approved_for_taskgraph:
        raise ValueError("ResearchDecisionPackage must be approved for TaskGraph planning")
    request.task_graph.validate_source_binding(
        request.research_decision_package,
        request.campaign_spec,
    )
    _validate_campaign_spec(request)
    _validate_method_modeling_parameter_decision(request)
    _validate_domain_node_binding(request)


def compile_vasp_preview_from_research_decision(
    request: VaspPreviewBridgeRequest,
) -> VaspInputPreviewReceipt:
    _validate_bridge_request(request)
    method_decision = request.method_modeling_parameter_decision.method_decision
    parameter_decision_set = request.method_modeling_parameter_decision.parameter_decision_set
    preview_request = VaspInputPreviewRequest(
        request_id=request.request_id,
        research_decision_package_ref=(
            request.research_decision_package.research_decision_package_id
        ),
        campaign_spec_ref=request.campaign_spec.campaign_id,
        task_graph_ref=request.task_graph.task_graph_id,
        task_node_ref=request.task_node_ref or _domain_task_graph_node_id(request),
        method_decision_ref=method_decision.method_decision_id,
        modeling_decision_ref=(
            request.method_modeling_parameter_decision.modeling_decision.modeling_decision_id
        ),
        parameter_decision_set_refs=[parameter_decision_set.parameter_decision_set_id],
        authorization_ticket_ref=request.authorization_ticket_ref,
        periodic_structure_ref=request.periodic_structure_ref,
        method_profile_ref=method_decision.method_profile_ref,
        task_family_decision=request.task_family_decision,
        source_refs=list(request.source_refs or method_decision.method_source_refs),
        operator_ref=request.operator_ref,
    )
    return compile_vasp_input_preview(preview_request)


def derive_vasp_structure_review_decision_from_research_decision(
    request: VaspPreviewBridgeRequest,
) -> VaspStructureReviewDecision:
    _validate_bridge_request(request)
    modeling_decision = request.method_modeling_parameter_decision.modeling_decision
    task_family = request.task_family_decision.task_family.value
    return derive_vasp_structure_review_decision(
        task_graph_ref=DomainRef(
            ref_id=request.task_graph.task_graph_id,
            ref_type="task_graph",
        ),
        modeling_decision_ref=DomainRef(
            ref_id=modeling_decision.modeling_decision_id,
            ref_type="modeling_decision",
        ),
        task_family_decision=request.task_family_decision,
        system_model_type=modeling_decision.system_model_type,
        task_intent=(
            f"{task_family} calculation for the approved "
            f"{modeling_decision.system_model_type} model"
        ),
        parent_structure_ref=_projected_parent_structure_ref(request),
    )


def build_vasp_structure_review_task_context_from_task_center_readiness(
    request: VaspPreviewReadinessGateRequest,
) -> VaspStructureReviewTaskContext:
    _validate_task_center_readiness(request)
    readiness = request.task_center_readiness
    if not isinstance(readiness, BaseModel):
        raise TypeError("TaskCenter readiness must be a typed model")
    readiness_package_id = _field_value(_object_field(readiness, "readiness_package_id"))
    _require_non_empty(readiness_package_id, "readiness_package_id")
    return VaspStructureReviewTaskContext.issue(
        task_ref=DomainRef(
            ref_id=_domain_task_graph_node_id(request.bridge_request),
            ref_type="calculation_task",
        ),
        task_center_readiness_ref=DomainRef(
            ref_id=readiness_package_id,
            ref_type="task_center_readiness",
        ),
        task_center_readiness_sha256=canonical_model_sha256(readiness),
        decision=derive_vasp_structure_review_decision_from_research_decision(
            request.bridge_request
        ),
    )


def deliver_vasp_candidate_from_task_center_readiness(
    request: VaspPreviewReadinessGateRequest,
    *,
    candidate_locator: str | Path | Sequence[StructureReviewImageSource],
    review_runtime: Any,
) -> Any:
    task_context = build_vasp_structure_review_task_context_from_task_center_readiness(request)
    if isinstance(candidate_locator, (str, Path)):
        candidate_path = Path(candidate_locator).expanduser().resolve(strict=True)
        if not candidate_path.is_file():
            raise ValueError("VASP structure-review candidate must resolve to a file")
        delivered_candidate: Path | tuple[StructureReviewImageSource, ...] = candidate_path
    else:
        delivered_candidate = tuple(
            StructureReviewImageSource.model_validate(item.model_dump(mode="python"))
            for item in candidate_locator
        )
        if not delivered_candidate:
            raise ValueError("VASP ordered structure-review candidates cannot be empty")
    register_task_context = getattr(review_runtime, "register_task_context", None)
    candidate_ready = getattr(review_runtime, "candidate_ready", None)
    if not callable(register_task_context) or not callable(candidate_ready):
        raise TypeError(
            "VASP structure-review runtime must register task context and deliver candidates"
        )
    register_task_context(task_context)
    return candidate_ready(
        task_ref=task_context.task_ref,
        candidate_locator=delivered_candidate,
    )


def compile_vasp_preview_from_task_center_readiness(
    request: VaspPreviewReadinessGateRequest,
) -> VaspInputPreviewReceipt:
    _validate_task_center_readiness(request)
    task_node_id = _domain_task_graph_node_id(request.bridge_request)
    bridge_request = request.bridge_request.model_copy(update={"request_id": task_node_id})
    return compile_vasp_preview_from_research_decision(bridge_request)


def _validate_task_center_readiness(
    request: VaspPreviewReadinessGateRequest,
) -> None:
    bridge_request = request.bridge_request
    readiness = request.task_center_readiness
    admission_state = _object_field(readiness, "admission_state")
    if _field_value(admission_state) != "admitted":
        raise ValueError("TaskCenter readiness must be admitted")
    if _object_field(readiness, "blockers"):
        raise ValueError("TaskCenter readiness must not carry blockers")
    _require_equal(
        "task_center_readiness.research_decision_package_ref",
        _object_field(readiness, "research_decision_package_ref"),
        bridge_request.research_decision_package.research_decision_package_id,
    )
    _require_equal(
        "task_center_readiness.campaign_ref",
        _object_field(readiness, "campaign_ref"),
        bridge_request.campaign_spec.campaign_id,
    )
    _require_equal(
        "task_center_readiness.task_graph_ref",
        _object_field(readiness, "task_graph_ref"),
        bridge_request.task_graph.task_graph_id,
    )
    task_node_ref = bridge_request.task_node_ref or _domain_task_graph_node_id(bridge_request)
    task_node_refs = _object_list(readiness, "task_node_refs")
    if task_node_ref not in task_node_refs:
        raise ValueError("task_center_readiness.task_node_refs must include task node")
    if _object_field(readiness, "dispatch_approval_state") != "not_dispatch_approved":
        raise ValueError("TaskCenter readiness must not approve dispatch")
    authorization_ticket_refs = _object_list(readiness, "authorization_ticket_refs")
    if bridge_request.authorization_ticket_ref not in authorization_ticket_refs:
        raise ValueError("authorization_ticket_ref must match TaskCenter readiness")


def _validate_campaign_spec(request: VaspPreviewBridgeRequest) -> None:
    package = request.research_decision_package
    campaign_spec = request.campaign_spec
    _require_equal(
        "campaign_spec.research_decision_package_ref",
        campaign_spec.research_decision_package_ref,
        package.research_decision_package_id,
    )
    _require_equal(
        "campaign_spec.selected_workflow_ref",
        campaign_spec.selected_workflow_ref,
        package.selected_workflow_ref,
    )
    _require_equal(
        "campaign_spec.selected_workflow_type",
        campaign_spec.selected_workflow_type,
        package.selected_workflow_type,
    )
    _require_equal(
        "campaign_spec.task_graph_ref",
        campaign_spec.task_graph_ref,
        request.task_graph.task_graph_id,
    )


def _validate_method_modeling_parameter_decision(
    request: VaspPreviewBridgeRequest,
) -> None:
    package = request.research_decision_package
    decision = request.method_modeling_parameter_decision
    _require_equal(
        "method_modeling_parameter_decision.selected_workflow_ref",
        decision.selected_workflow_ref,
        package.selected_workflow_ref,
    )
    _require_equal(
        "method_modeling_parameter_decision.selected_workflow_type",
        decision.selected_workflow_type,
        package.selected_workflow_type,
    )
    _require_equal(
        "method_decision_ref",
        decision.method_decision.method_decision_id,
        package.method_decision_ref,
    )
    _require_equal(
        "modeling_decision_ref",
        decision.modeling_decision.modeling_decision_id,
        package.modeling_decision_ref,
    )
    expected_parameter_refs = [decision.parameter_decision_set.parameter_decision_set_id]
    if expected_parameter_refs != package.parameter_decision_set_refs:
        raise ValueError("parameter_decision_set_refs must match ResearchDecisionPackage")


def _validate_domain_node_binding(request: VaspPreviewBridgeRequest) -> None:
    package = request.research_decision_package
    domain_node = _domain_node_for_package(request.campaign_spec, package)
    _require_equal(
        "domain_node.method_decision_ref",
        _mapping_str(domain_node, "method_decision_ref"),
        package.method_decision_ref,
    )
    _require_equal(
        "domain_node.modeling_decision_ref",
        _mapping_str(domain_node, "modeling_decision_ref"),
        package.modeling_decision_ref,
    )
    parameter_refs = domain_node.get("parameter_decision_set_refs")
    if parameter_refs != package.parameter_decision_set_refs:
        raise ValueError("domain_node.parameter_decision_set_refs must match package")
    domain_node_id = _mapping_str(domain_node, "node_id")
    graph_ref_ids = {node.task_ref_id for node in request.task_graph.nodes}
    if domain_node_id not in graph_ref_ids:
        raise ValueError("task_graph must include the campaign domain node ref")


def _domain_task_graph_node_id(request: VaspPreviewBridgeRequest) -> str:
    domain_node = _domain_node_for_package(request.campaign_spec, request.research_decision_package)
    domain_node_id = _mapping_str(domain_node, "node_id")
    for node in request.task_graph.nodes:
        if node.task_ref_id == domain_node_id:
            return node.node_id
    raise ValueError("task_graph must include the campaign domain node ref")


def _projected_parent_structure_ref(
    request: VaspPreviewBridgeRequest,
) -> DomainRef | None:
    modeling_decision = request.method_modeling_parameter_decision.modeling_decision
    if modeling_decision.system_model_type != "slab":
        return None
    slab_ref = modeling_decision.surface_model.get("slab_ref")
    if not isinstance(slab_ref, str) or not slab_ref.strip():
        raise ValueError("surface_model.slab_ref must be a non-empty string")
    return DomainRef(ref_id=slab_ref, ref_type="canonical_structure")


def _domain_node_for_package(
    campaign_spec: CampaignSpecModel,
    package: ResearchDecisionPackageModel,
) -> Mapping[str, object]:
    for node in campaign_spec.domain_nodes:
        if not isinstance(node, Mapping):
            continue
        if node.get("research_decision_package_ref") == package.research_decision_package_id:
            return node
    raise ValueError("campaign_spec.domain_nodes must include the ResearchDecisionPackage")


def _mapping_str(mapping: Mapping[str, object], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _require_equal(field: str, actual: object, expected: object) -> None:
    if actual != expected:
        raise ValueError(f"{field} must match ResearchDecisionPackage")


def _object_field(value: Any, field: str) -> Any:
    field_value = value.get(field) if isinstance(value, Mapping) else getattr(value, field, None)
    if field_value is None:
        raise ValueError(f"{field} must be present")
    return field_value


def _object_list(value: Any, field: str) -> list[Any]:
    field_value = _object_field(value, field)
    if not isinstance(field_value, list) or not field_value:
        raise ValueError(f"{field} must be a non-empty list")
    return field_value


def _field_value(value: Any) -> str:
    enum_value = getattr(value, "value", value)
    return str(enum_value)


def _require_non_empty(value: str | None, field: str) -> None:
    if value is None or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
