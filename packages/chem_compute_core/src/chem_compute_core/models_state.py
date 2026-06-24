from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator

from chem_compute_core.contracts import ClaimEligibility


class MissionState(StrEnum):
    DRAFTED = "drafted"
    PLANNED = "planned"
    VALIDATED = "validated"
    BLOCKED = "blocked"


class TaskGraphState(StrEnum):
    DRAFTED = "drafted"
    PLANNED = "planned"
    VALIDATED = "validated"
    BLOCKED = "blocked"


class NodeExecutionState(StrEnum):
    PREPARED = "prepared"
    VALIDATED = "validated"
    BLOCKED = "blocked"


class MissionCreateRequest(BaseModel):
    mission_id: str = Field(min_length=1)
    user_goal_text: str = Field(min_length=1)
    normalized_goal_summary: str | None = None
    mission_state: MissionState = MissionState.DRAFTED
    current_campaign_ref: str | None = None
    selected_program_refs: list[str] = Field(default_factory=list)
    source_need_refs: list[str] = Field(default_factory=list)
    resource_envelope_ref: str | None = None
    qualification_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    blocked_reason_refs: list[str] = Field(default_factory=list)


class CampaignSeedRequest(BaseModel):
    campaign_id: str = Field(min_length=1)
    mission_ref: str = Field(min_length=1)
    campaign_state: MissionState = MissionState.PLANNED
    task_graph_ref: str | None = None
    route_policy_ref: str | None = None
    hypothesis_refs: list[str] = Field(default_factory=list)
    reference_state_ref: str | None = None


class TaskGraphSeedRequest(BaseModel):
    task_graph_id: str = Field(min_length=1)
    campaign_ref: str = Field(min_length=1)
    graph_state: TaskGraphState = TaskGraphState.DRAFTED
    node_refs: list[str] = Field(min_length=1)
    edge_refs: list[dict[str, Any]] = Field(default_factory=list)
    replan_count: int = Field(default=0, ge=0)
    authorization_summary: dict[str, Any] = Field(default_factory=dict)


class TaskNodeCreateRequest(BaseModel):
    node_id: str = Field(min_length=1)
    task_graph_ref: str = Field(min_length=1)
    node_type: str = Field(min_length=1)
    owner_package: str = Field(min_length=1)
    capability_ref: str = Field(min_length=1)
    node_state: NodeExecutionState = NodeExecutionState.PREPARED
    input_refs: list[str] = Field(default_factory=list)
    output_role_plan: dict[str, Any] = Field(default_factory=dict)
    authorization_ticket_ref: str | None = None
    failure_policy_ref: str | None = None
    resource_limits: dict[str, Any] = Field(default_factory=dict)
    expected_output_roles: list[str] = Field(default_factory=list)
    qualification_ceiling: str = "dry_run"


class MissionModel(BaseModel):
    mission_id: str
    user_goal_text: str
    normalized_goal_summary: str | None = None
    mission_state: MissionState = MissionState.DRAFTED
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    current_campaign_ref: str | None = None
    selected_program_refs: list[str] = Field(default_factory=list)
    source_need_refs: list[str] = Field(default_factory=list)
    resource_envelope_ref: str | None = None
    qualification_ceiling: ClaimEligibility = ClaimEligibility.ENGINEERING_VALIDATION
    blocked_reason_refs: list[str] = Field(default_factory=list)


class CampaignModel(BaseModel):
    campaign_id: str
    mission_ref: str
    campaign_state: MissionState = MissionState.PLANNED
    task_graph_ref: str | None = None
    route_policy_ref: str | None = None
    hypothesis_refs: list[str] = Field(default_factory=list)
    reference_state_ref: str | None = None


class TaskGraphModel(BaseModel):
    task_graph_id: str
    campaign_ref: str
    graph_state: TaskGraphState = TaskGraphState.DRAFTED
    node_refs: list[str] = Field(min_length=1)
    edge_refs: list[dict[str, Any]] = Field(default_factory=list)
    replan_count: int = Field(default=0, ge=0)
    authorization_summary: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_edges_reference_declared_nodes(self) -> TaskGraphModel:
        node_ids = set(self.node_refs)
        for edge in self.edge_refs:
            source = edge.get("source_node_id")
            target = edge.get("target_node_id")
            if source not in node_ids or target not in node_ids:
                raise ValueError("edge_refs must reference declared node_refs")
        return self


class TaskNodeModel(BaseModel):
    node_id: str
    task_graph_ref: str
    node_type: str
    owner_package: str
    capability_ref: str
    node_state: NodeExecutionState = NodeExecutionState.PREPARED
    input_refs: list[str] = Field(default_factory=list)
    output_role_plan: dict[str, Any] = Field(default_factory=dict)
    authorization_ticket_ref: str | None = None
    failure_policy_ref: str | None = None
    resource_limits: dict[str, Any] = Field(default_factory=dict)
    expected_output_roles: list[str] = Field(default_factory=list)
    qualification_ceiling: str = "dry_run"


def build_mission_model_from_request(request: MissionCreateRequest) -> MissionModel:
    return MissionModel(**request.model_dump())


def build_campaign_seed(request: CampaignSeedRequest) -> CampaignModel:
    return CampaignModel(**request.model_dump())


def build_task_graph_seed(request: TaskGraphSeedRequest) -> TaskGraphModel:
    return TaskGraphModel(**request.model_dump())


def build_task_node(request: TaskNodeCreateRequest) -> TaskNodeModel:
    return TaskNodeModel(**request.model_dump())
