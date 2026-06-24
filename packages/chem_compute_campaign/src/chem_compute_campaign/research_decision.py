from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_lit import SourceQualityGate

_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS: Final = [
    "TaskGraphModel",
    "final_domain_input",
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
]


class SourceNeedSet(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_need_id: str
    research_question_ref: str
    provider_candidates: list[str]
    required_source_types: list[str]
    required_evidence_roles: list[str]
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_source_needs(self) -> SourceNeedSet:
        _require_non_empty(self.source_need_id, "source_need_id")
        _require_non_empty(self.research_question_ref, "research_question_ref")
        _require_non_empty_list(self.provider_candidates, "provider_candidates")
        _require_non_empty_list(self.required_source_types, "required_source_types")
        _require_non_empty_list(self.required_evidence_roles, "required_evidence_roles")
        return self


class ResearchContextPackageModel(BaseModel):
    model_config = ConfigDict(frozen=True)

    context_id: str
    research_question_ref: str
    source_records: list[str]
    old_project_refs: list[str] = Field(default_factory=list)
    tool_capability_refs: list[str] = Field(default_factory=list)
    background_evidence: list[dict[str, object]] = Field(default_factory=list)
    method_evidence: list[dict[str, object]] = Field(default_factory=list)
    parameter_evidence: list[dict[str, object]] = Field(default_factory=list)
    conflicting_evidence: list[dict[str, object]] = Field(default_factory=list)
    tool_availability: list[dict[str, object]] = Field(default_factory=list)
    evidence_gaps: list[str] = Field(default_factory=list)
    block_reasons: list[str] = Field(default_factory=list)
    evidence_ceiling: str = "method_or_parameter_reference_only"
    blocks_candidate_workflows: bool = False
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(_FORBIDDEN_RESEARCH_QUESTION_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_context(self) -> ResearchContextPackageModel:
        _require_non_empty(self.context_id, "context_id")
        _require_non_empty(self.research_question_ref, "research_question_ref")
        _require_non_empty_list(self.source_records, "source_records")
        return self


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


def infer_source_needs_for_research_question(question: ResearchQuestionModel) -> SourceNeedSet:
    required_source_types = [
        "primary_literature",
        "official_software_documentation",
        "legacy_behavior_reference",
        "tool_availability_audit",
    ]
    if question.target_system.get("research_task_kind") == "ml_screening":
        required_source_types.append("dataset_metadata")
    return SourceNeedSet(
        source_need_id=f"source-needs.{question.research_question_id}",
        research_question_ref=question.research_question_id,
        provider_candidates=["provider.crossref", "provider.openalex"],
        required_source_types=required_source_types,
        required_evidence_roles=["background_evidence", "method_evidence", "parameter_evidence"],
    )


def build_research_context_package(request: Mapping[str, Any]) -> ResearchContextPackageModel:
    question = request.get("research_question")
    if not isinstance(question, ResearchQuestionModel):
        raise ValueError("research_question must be a ResearchQuestionModel")
    source_needs = request.get("source_needs")
    if not isinstance(source_needs, SourceNeedSet):
        raise ValueError("source_needs must be a SourceNeedSet")
    source_quality_gate = request.get("source_quality_gate")
    if not isinstance(source_quality_gate, SourceQualityGate):
        raise ValueError("source_quality_gate must be a SourceQualityGate")

    source_records = _optional_str_list(request, "source_records")
    if not source_records:
        source_records = [
            *source_quality_gate.accepted_source_refs,
            *source_quality_gate.background_only_source_refs,
        ]
    method_evidence = _evidence_records(source_quality_gate.method_evidence_source_refs)
    parameter_evidence = _evidence_records(source_quality_gate.parameter_evidence_source_refs)
    background_evidence = _evidence_records(source_quality_gate.background_only_source_refs)
    evidence_gaps = [flag for flag in source_quality_gate.quality_flags if flag.endswith("_gap")]
    if not method_evidence:
        evidence_gaps.append("method_evidence_gap")
    if not parameter_evidence and "parameter_evidence_gap" not in evidence_gaps:
        evidence_gaps.append("parameter_evidence_gap")
    block_reasons = list(dict.fromkeys(evidence_gaps))
    return ResearchContextPackageModel(
        context_id=f"context.{question.research_question_id}",
        research_question_ref=question.research_question_id,
        source_records=source_records,
        old_project_refs=_optional_str_list(request, "old_project_refs"),
        tool_capability_refs=_optional_str_list(request, "tool_capability_refs"),
        background_evidence=background_evidence,
        method_evidence=method_evidence,
        parameter_evidence=parameter_evidence,
        conflicting_evidence=_optional_dict_list(request, "conflicting_evidence"),
        tool_availability=_tool_availability_records(
            _optional_str_list(request, "tool_capability_refs")
        ),
        evidence_gaps=block_reasons,
        block_reasons=block_reasons,
        blocks_candidate_workflows=bool(block_reasons),
    )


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


def _optional_dict_list(payload: Mapping[str, Any], key: str) -> list[dict[str, object]]:
    value = payload.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, Mapping) for item in value):
        raise ValueError(f"{key} must be a list of objects")
    return [dict(item) for item in value]


def _evidence_records(source_refs: list[str]) -> list[dict[str, object]]:
    return [{"source_ref": source_ref} for source_ref in source_refs]


def _tool_availability_records(tool_refs: list[str]) -> list[dict[str, object]]:
    return [{"tool_ref": tool_ref, "authority": "availability_only"} for tool_ref in tool_refs]


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _require_non_empty_list(value: list[str], field_name: str) -> None:
    if not value:
        raise ValueError(f"{field_name} must be non-empty")
