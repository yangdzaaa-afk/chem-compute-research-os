from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, model_validator

FORBIDDEN_SOURCE_ROUTE_OUTPUTS: Final = [
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
]


class SourceRouteRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    route_id: str
    research_question_ref: str
    query_intent: str
    provider_candidates: list[str]
    source_candidates: list[dict[str, object]]
    tool_capability_refs: list[str] = Field(default_factory=list)
    old_project_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_request(self) -> SourceRouteRequest:
        _require_non_empty(self.route_id, "route_id")
        _require_non_empty(self.research_question_ref, "research_question_ref")
        _require_non_empty(self.query_intent, "query_intent")
        _require_non_empty_list(self.provider_candidates, "provider_candidates")
        if not self.source_candidates:
            raise ValueError("source_candidates must be non-empty")
        for index, candidate in enumerate(self.source_candidates):
            _require_non_empty_mapping_key(candidate, "source_ref", f"source_candidates[{index}]")
            _require_non_empty_mapping_key(candidate, "source_type", f"source_candidates[{index}]")
        return self


class SourceRoutePackage(BaseModel):
    model_config = ConfigDict(frozen=True)

    route_id: str
    research_question_ref: str
    query_intent: str
    provider_candidates: list[str]
    source_candidates: list[dict[str, object]]
    tool_capability_refs: list[str] = Field(default_factory=list)
    old_project_refs: list[str] = Field(default_factory=list)
    evidence_ceiling: str = "background_only"
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(FORBIDDEN_SOURCE_ROUTE_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_package(self) -> SourceRoutePackage:
        _require_non_empty(self.route_id, "route_id")
        _require_non_empty(self.research_question_ref, "research_question_ref")
        _require_non_empty(self.query_intent, "query_intent")
        _require_non_empty_list(self.provider_candidates, "provider_candidates")
        if not self.source_candidates:
            raise ValueError("source_candidates must be non-empty")
        for index, candidate in enumerate(self.source_candidates):
            _require_non_empty_mapping_key(candidate, "source_ref", f"source_candidates[{index}]")
            _require_non_empty_mapping_key(candidate, "source_type", f"source_candidates[{index}]")
        return self


def build_source_route_package(
    request: SourceRouteRequest | Mapping[str, Any],
) -> SourceRoutePackage:
    route_request = (
        request
        if isinstance(request, SourceRouteRequest)
        else SourceRouteRequest.model_validate(request)
    )
    return SourceRoutePackage(
        route_id=route_request.route_id,
        research_question_ref=route_request.research_question_ref,
        query_intent=route_request.query_intent,
        provider_candidates=route_request.provider_candidates,
        source_candidates=route_request.source_candidates,
        tool_capability_refs=route_request.tool_capability_refs,
        old_project_refs=route_request.old_project_refs,
    )


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _require_non_empty_list(value: list[str], field_name: str) -> None:
    if not value:
        raise ValueError(f"{field_name} must be non-empty")


def _require_non_empty_mapping_key(
    payload: Mapping[str, object],
    key: str,
    path: str,
) -> None:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{path}.{key} must be a non-empty string")
