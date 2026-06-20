from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from chem_compute_core.contracts import (
    CalculationTask,
    ClaimEligibility,
    DomainRef,
    EngineFamily,
    EvidenceLevel,
    WorkflowEdge,
    WorkflowGraph,
    WorkflowNode,
)

_SPEC_SCHEMA_VERSION: Final = "chem_compute.campaign_plan_spec.v1"
_PAYLOAD_SCHEMA_VERSION: Final = "chem_compute.cli.campaign_plan.v1"
_VALIDATION_PAYLOAD_SCHEMA_VERSION: Final = "chem_compute.cli.campaign_spec_validation.v1"
_CROSSREF_DRY_RUN_PROVIDER_ID: Final = "provider.crossref"
_VASP_DRY_RUN_ENGINE_ID: Final = "vasp.default"
_VASP_DRY_RUN_METHOD_PROFILE_ID: Final = "vasp.dry_run.skeleton.v1"


@dataclass(frozen=True)
class _LiteratureQuerySpec:
    query: str
    provider_id: str
    rows: int


@dataclass(frozen=True)
class _EnginePlanSpec:
    engine_id: str
    family: EngineFamily
    method_profile_id: str


@dataclass(frozen=True)
class _CampaignPlanSpec:
    campaign_id: str
    hypothesis_id: str
    hypothesis_text: str
    literature_query: _LiteratureQuerySpec
    engine: _EnginePlanSpec
    task: CalculationTask

    @classmethod
    def from_mapping(cls, payload: Mapping[str, object]) -> _CampaignPlanSpec:
        schema_version = payload.get("schema_version")
        if schema_version is not None and schema_version != _SPEC_SCHEMA_VERSION:
            raise ValueError(f"schema_version must be {_SPEC_SCHEMA_VERSION!r}")

        campaign_id = _required_str(payload, "campaign_id", "campaign_id")
        hypothesis = _required_mapping(payload, "hypothesis", "hypothesis")
        hypothesis_id = _required_str(hypothesis, "id", "hypothesis.id")
        hypothesis_text = _required_str(hypothesis, "text", "hypothesis.text")

        literature_query = _parse_literature_query(
            _required_mapping(payload, "literature_query", "literature_query")
        )
        engine = _parse_engine(_required_mapping(payload, "engine", "engine"))
        task_payload = _required_mapping(payload, "task", "task")
        task = CalculationTask(
            task_id=_required_str(task_payload, "task_id", "task.task_id"),
            engine_family=engine.family,
            method_profile_id=engine.method_profile_id,
            campaign_id=campaign_id,
            hypothesis_refs=[hypothesis_id],
            requested_properties=_optional_str_list(
                task_payload,
                "requested_properties",
                "task.requested_properties",
            ),
        )
        return cls(
            campaign_id=campaign_id,
            hypothesis_id=hypothesis_id,
            hypothesis_text=hypothesis_text,
            literature_query=literature_query,
            engine=engine,
            task=task,
        )


def build_campaign_plan_cli_payload(spec: Mapping[str, object]) -> dict[str, object]:
    """Build an inspectable campaign plan without provider, engine, runner, or store calls."""
    plan_spec = _CampaignPlanSpec.from_mapping(spec)
    workflow_graph = _build_plan_workflow_graph(plan_spec)
    return {
        "schema_version": _PAYLOAD_SCHEMA_VERSION,
        "campaign_id": plan_spec.campaign_id,
        "hypothesis": {
            "id": plan_spec.hypothesis_id,
            "text": plan_spec.hypothesis_text,
        },
        "literature_query": {
            "query": plan_spec.literature_query.query,
            "provider_id": plan_spec.literature_query.provider_id,
            "rows": plan_spec.literature_query.rows,
        },
        "engine": {
            "engine_id": plan_spec.engine.engine_id,
            "family": plan_spec.engine.family.value,
            "method_profile_id": plan_spec.engine.method_profile_id,
        },
        "task": {
            "task_id": plan_spec.task.task_id,
            "method_profile_id": plan_spec.engine.method_profile_id,
            "requested_properties": list(plan_spec.task.requested_properties),
        },
        "workflow": {
            "graph_id": workflow_graph.graph_id,
            "node_ids": [node.node_id for node in workflow_graph.nodes],
            "nodes": [
                {
                    "node_id": node.node_id,
                    "ref": {
                        "id": node.task_ref.ref_id,
                        "type": node.task_ref.ref_type,
                    },
                    "depends_on": list(node.depends_on),
                }
                for node in workflow_graph.nodes
            ],
            "edges": [
                {
                    "source": edge.source_node_id,
                    "target": edge.target_node_id,
                    "relation": edge.relation,
                }
                for edge in workflow_graph.edges
            ],
        },
        "evidence": {
            "level": EvidenceLevel.DRY_RUN.value,
            "claim_eligibility": ClaimEligibility.ENGINEERING_VALIDATION.value,
            "claim_release": "none",
        },
        "safety": {
            "literature_provider_call": False,
            "plugin_renderer_call": False,
            "runner_submission": False,
            "external_compute": False,
            "persistent_writes": False,
            "claim_release": "none",
        },
    }


def build_campaign_spec_validation_cli_payload(spec: Mapping[str, object]) -> dict[str, object]:
    """Validate a campaign spec without provider, engine, runner, or store calls."""
    plan_spec = _CampaignPlanSpec.from_mapping(spec)
    return {
        "schema_version": _VALIDATION_PAYLOAD_SCHEMA_VERSION,
        "valid": True,
        "status": "pass",
        "campaign_id": plan_spec.campaign_id,
        "hypothesis": {
            "id": plan_spec.hypothesis_id,
        },
        "literature_query": {
            "provider_id": plan_spec.literature_query.provider_id,
            "rows": plan_spec.literature_query.rows,
        },
        "engine": {
            "engine_id": plan_spec.engine.engine_id,
            "family": plan_spec.engine.family.value,
            "method_profile_id": plan_spec.engine.method_profile_id,
        },
        "task": {
            "task_id": plan_spec.task.task_id,
            "requested_properties": list(plan_spec.task.requested_properties),
        },
        "evidence": {
            "level": EvidenceLevel.DRY_RUN.value,
            "claim_eligibility": ClaimEligibility.ENGINEERING_VALIDATION.value,
            "claim_release": "none",
        },
        "safety": {
            "literature_provider_call": False,
            "plugin_renderer_call": False,
            "runner_submission": False,
            "external_compute": False,
            "persistent_writes": False,
            "claim_release": "none",
        },
    }


def _parse_literature_query(payload: Mapping[str, object]) -> _LiteratureQuerySpec:
    provider_id = _required_str(payload, "provider_id", "literature_query.provider_id")
    if provider_id != _CROSSREF_DRY_RUN_PROVIDER_ID:
        raise ValueError(f"literature_query.provider_id must be {_CROSSREF_DRY_RUN_PROVIDER_ID!r}")
    return _LiteratureQuerySpec(
        query=_required_str(payload, "query", "literature_query.query"),
        provider_id=provider_id,
        rows=_required_int(payload, "rows", "literature_query.rows"),
    )


def _parse_engine(payload: Mapping[str, object]) -> _EnginePlanSpec:
    family_value = _required_str(payload, "family", "engine.family")
    try:
        family = EngineFamily(family_value)
    except ValueError as exc:
        allowed = ", ".join(member.value for member in EngineFamily)
        raise ValueError(f"engine.family must be one of: {allowed}") from exc
    engine_id = _required_str(payload, "engine_id", "engine.engine_id")
    if family is EngineFamily.VASP and engine_id != _VASP_DRY_RUN_ENGINE_ID:
        raise ValueError(f"engine.engine_id must be {_VASP_DRY_RUN_ENGINE_ID!r}")
    method_profile_id = _required_str(payload, "method_profile_id", "engine.method_profile_id")
    if family is EngineFamily.VASP and method_profile_id != _VASP_DRY_RUN_METHOD_PROFILE_ID:
        raise ValueError(f"engine.method_profile_id must be {_VASP_DRY_RUN_METHOD_PROFILE_ID!r}")
    return _EnginePlanSpec(
        engine_id=engine_id,
        family=family,
        method_profile_id=method_profile_id,
    )


def _build_plan_workflow_graph(spec: _CampaignPlanSpec) -> WorkflowGraph:
    hypothesis_ref = DomainRef(ref_id=spec.hypothesis_id, ref_type="hypothesis")
    literature_query_ref = DomainRef(
        ref_id=f"{spec.campaign_id}.literature_query",
        ref_type="literature_query",
    )
    task_ref = DomainRef(ref_id=spec.task.task_id, ref_type="calculation_task")
    claim_review_ref = DomainRef(ref_id=f"{spec.campaign_id}.claim_review", ref_type="claim_review")
    nodes = [
        WorkflowNode(node_id="hypothesis_refine", task_ref=hypothesis_ref),
        WorkflowNode(
            node_id="literature_query_plan",
            task_ref=literature_query_ref,
            depends_on=["hypothesis_refine"],
        ),
        WorkflowNode(
            node_id="engine_task_plan",
            task_ref=task_ref,
            depends_on=["literature_query_plan"],
        ),
        WorkflowNode(
            node_id="claim_review",
            task_ref=claim_review_ref,
            depends_on=["engine_task_plan"],
        ),
    ]
    edges = [
        WorkflowEdge(
            source_node_id="hypothesis_refine",
            target_node_id="literature_query_plan",
            relation="hypothesis_to_literature_query",
        ),
        WorkflowEdge(
            source_node_id="literature_query_plan",
            target_node_id="engine_task_plan",
            relation="literature_context_to_engine_task",
        ),
        WorkflowEdge(
            source_node_id="engine_task_plan",
            target_node_id="claim_review",
            relation="planned_task_to_claim_review",
        ),
    ]
    return WorkflowGraph(graph_id=f"{spec.campaign_id}.plan.workflow", nodes=nodes, edges=edges)


def _required_mapping(
    payload: Mapping[str, object],
    key: str,
    path: str,
) -> Mapping[str, object]:
    value = payload.get(key)
    if not isinstance(value, Mapping):
        raise ValueError(f"{path} must be an object")
    return value


def _required_str(payload: Mapping[str, object], key: str, path: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{path} must be a non-empty string")
    return value


def _required_int(payload: Mapping[str, object], key: str, path: str) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{path} must be a non-negative integer")
    return value


def _optional_str_list(payload: Mapping[str, object], key: str, path: str) -> list[str]:
    value = payload.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{path} must be a list of strings")
    return list(value)
