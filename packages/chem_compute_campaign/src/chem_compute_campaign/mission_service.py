from __future__ import annotations

from chem_compute_core.models_state import (
    CampaignModel,
    CampaignSeedRequest,
    MissionCreateRequest,
    MissionModel,
    TaskGraphModel,
    TaskGraphSeedRequest,
    build_campaign_seed,
    build_mission_model_from_request,
    build_task_graph_seed,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator


class MissionDraftRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    draft_id: str
    user_goal_text: str
    mission_id: str | None = None
    clarification_flags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> MissionDraftRequest:
        _require_non_empty(self.draft_id, "draft_id")
        _require_non_empty(self.user_goal_text, "user_goal_text")
        if self.mission_id is not None:
            _require_non_empty(self.mission_id, "mission_id")
        return self


class MissionDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    draft_id: str
    mission_id: str | None = None
    user_goal_text: str
    normalized_goal_summary: str
    clarification_flags: list[str] = Field(default_factory=list)
    requires_clarification: bool = False
    qualification_ceiling: str = "engineering_validation"
    side_effect_level: str = "P0"


class MissionSeedRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    mission_id: str
    campaign_id: str
    task_graph_id: str
    user_goal_text: str
    normalized_goal_summary: str | None = None
    node_refs: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_request(self) -> MissionSeedRequest:
        _require_non_empty(self.mission_id, "mission_id")
        _require_non_empty(self.campaign_id, "campaign_id")
        _require_non_empty(self.task_graph_id, "task_graph_id")
        _require_non_empty(self.user_goal_text, "user_goal_text")
        for index, node_ref in enumerate(self.node_refs):
            _require_non_empty(node_ref, f"node_refs[{index}]")
        return self


class MissionSeedReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    receipt_id: str
    mission: MissionModel
    campaign: CampaignModel
    task_graph: TaskGraphModel
    mission_ref: str
    campaign_ref: str
    planned_task_graph_ref: str
    normalized_goal_summary: str
    qualification_ceiling: str = "engineering_validation"
    side_effect_level: str = "P0"
    limitations: list[str] = Field(
        default_factory=lambda: [
            "local seed only",
            "no task execution",
            "no claim release",
        ]
    )


def build_mission_draft(request: MissionDraftRequest) -> MissionDraft:
    normalized = " ".join(request.user_goal_text.split())
    return MissionDraft(
        draft_id=request.draft_id,
        mission_id=request.mission_id,
        user_goal_text=request.user_goal_text,
        normalized_goal_summary=normalized,
        clarification_flags=list(request.clarification_flags),
        requires_clarification=bool(request.clarification_flags),
    )


def build_mission_seed(request: MissionSeedRequest) -> MissionSeedReceipt:
    normalized = request.normalized_goal_summary or " ".join(request.user_goal_text.split())
    mission = build_mission_model_from_request(
        MissionCreateRequest(
            mission_id=request.mission_id,
            user_goal_text=request.user_goal_text,
            normalized_goal_summary=normalized,
            current_campaign_ref=request.campaign_id,
        )
    )
    campaign = build_campaign_seed(
        CampaignSeedRequest(
            campaign_id=request.campaign_id,
            mission_ref=mission.mission_id,
            task_graph_ref=request.task_graph_id,
        )
    )
    task_graph = build_task_graph_seed(
        TaskGraphSeedRequest(
            task_graph_id=request.task_graph_id,
            campaign_ref=campaign.campaign_id,
            node_refs=list(request.node_refs),
        )
    )
    return MissionSeedReceipt(
        receipt_id=f"{request.mission_id}.seed-receipt",
        mission=mission,
        campaign=campaign,
        task_graph=task_graph,
        mission_ref=mission.mission_id,
        campaign_ref=campaign.campaign_id,
        planned_task_graph_ref=task_graph.task_graph_id,
        normalized_goal_summary=normalized,
    )


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
