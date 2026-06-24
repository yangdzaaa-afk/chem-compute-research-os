from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, model_validator

_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS: Final = [
    "TaskGraphModel",
    "final_domain_input",
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
]


class ResearchQuestionModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    research_question_id: str
    mission_ref: str
    user_goal_text: str
    normalized_question: str
    target_system: dict[str, object]
    target_properties: list[str]
    accuracy_expectation: str | None = None
    budget_constraints: dict[str, object] = Field(default_factory=dict)
    required_outputs: list[str] = Field(default_factory=list)
    ambiguity_flags: list[str] = Field(default_factory=list)
    blocks_taskgraph_compilation: bool = False
    clarification_required: bool = False
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_research_question(self) -> ResearchQuestionModel:
        _require_non_empty(self.research_question_id, "research_question_id")
        _require_non_empty(self.mission_ref, "mission_ref")
        _require_non_empty(self.user_goal_text, "user_goal_text")
        _require_non_empty(self.normalized_question, "normalized_question")
        if not self.target_system:
            raise ValueError("target_system must be a non-empty mapping")
        if not self.target_properties and not self.ambiguity_flags:
            raise ValueError("target_properties must be non-empty")
        return self


def build_research_question_from_mission(mission: Mapping[str, Any]) -> ResearchQuestionModel:
    mission_ref = _mapping_str(mission, "mission_id")
    user_goal_text = _mapping_str(mission, "user_goal_text")
    classification = _classify_goal(user_goal_text)
    ambiguity_flags = _ambiguity_flags(classification)
    blocks_taskgraph = bool(ambiguity_flags)
    return ResearchQuestionModel(
        research_question_id=f"rq.{mission_ref}",
        mission_ref=mission_ref,
        user_goal_text=user_goal_text,
        normalized_question=classification.normalized_question,
        target_system={
            "research_task_kind": classification.research_task_kind,
            **classification.target_system,
        },
        target_properties=classification.target_properties,
        accuracy_expectation=_optional_mapping_str(mission, "accuracy_expectation"),
        budget_constraints=_optional_mapping(mission, "budget_constraints"),
        required_outputs=_optional_str_list(mission, "required_outputs"),
        ambiguity_flags=ambiguity_flags,
        blocks_taskgraph_compilation=blocks_taskgraph,
        clarification_required=blocks_taskgraph,
    )


@dataclass(frozen=True)
class _GoalClassification:
    research_task_kind: str
    normalized_question: str
    target_system: Mapping[str, object]
    target_properties: list[str]


def _classify_goal(user_goal_text: str) -> _GoalClassification:
    goal = user_goal_text.lower()
    if "adsorption" in goal or "adsorb" in goal:
        return _GoalClassification(
            research_task_kind="surface_adsorption",
            normalized_question="surface_adsorption question: adsorption energy and site comparison",
            target_system={"system_class": "surface"},
            target_properties=["adsorption_energy", "adsorption_sites"],
        )
    if "diffusion" in goal or "barrier" in goal:
        return _GoalClassification(
            research_task_kind="diffusion",
            normalized_question="diffusion question: migration barrier estimation",
            target_system={"system_class": "solid_state"},
            target_properties=["diffusion_barrier"],
        )
    if "thermochemistry" in goal or "reaction energy" in goal or "formation" in goal:
        return _GoalClassification(
            research_task_kind="thermochemistry",
            normalized_question="thermochemistry question: reaction energy comparison",
            target_system={"system_class": "molecular_or_reaction"},
            target_properties=["reaction_energy"],
        )
    if "defect" in goal or "vacancy" in goal:
        return _GoalClassification(
            research_task_kind="defect_stability",
            normalized_question="defect_stability question: defect formation energy comparison",
            target_system={"system_class": "defect"},
            target_properties=["defect_formation_energy"],
        )
    if "ml" in goal or "machine learning" in goal or "screen" in goal or "surrogate" in goal:
        return _GoalClassification(
            research_task_kind="ml_screening",
            normalized_question="ml_screening question: candidate ranking before validation",
            target_system={"system_class": "dataset_or_candidate_set"},
            target_properties=["candidate_ranking"],
        )
    return _GoalClassification(
        research_task_kind="ambiguous",
        normalized_question="ambiguous question: clarification required before route planning",
        target_system={"system_class": "unknown"},
        target_properties=[],
    )


def _ambiguity_flags(classification: _GoalClassification) -> list[str]:
    if classification.research_task_kind != "ambiguous":
        return []
    return [
        "target_system_missing",
        "target_property_missing",
        "research_task_kind_unclear",
    ]


def _mapping_str(payload: Mapping[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _optional_mapping_str(payload: Mapping[str, Any], key: str) -> str | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string when provided")
    return value


def _optional_mapping(payload: Mapping[str, Any], key: str) -> Mapping[str, object]:
    value = payload.get(key, {})
    if not isinstance(value, Mapping):
        raise ValueError(f"{key} must be an object")
    return dict(value)


def _optional_str_list(payload: Mapping[str, Any], key: str) -> list[str]:
    value = payload.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{key} must be a list of strings")
    return list(value)


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
