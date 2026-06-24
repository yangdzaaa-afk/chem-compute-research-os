from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_lit.source_route import FORBIDDEN_SOURCE_ROUTE_OUTPUTS, SourceRoutePackage

_BACKGROUND_ONLY_SOURCE_TYPES = {
    "editorial",
    "comment",
    "news",
    "news-item",
    "news & views",
    "review",
    "magazine",
}
_PARAMETER_EVIDENCE_SOURCE_TYPES = {
    "journal-article",
    "methods-paper",
    "official-documentation",
    "official-standard",
    "dataset",
    "preprint",
}


class SourceQualityGate(BaseModel):
    model_config = ConfigDict(frozen=True)

    gate_id: str
    route_package_ref: str
    status: str
    accepted_source_refs: list[str] = Field(default_factory=list)
    rejected_source_refs: list[str] = Field(default_factory=list)
    background_only_source_refs: list[str] = Field(default_factory=list)
    method_evidence_source_refs: list[str] = Field(default_factory=list)
    parameter_evidence_source_refs: list[str] = Field(default_factory=list)
    quality_flags: list[str] = Field(default_factory=list)
    no_claim_boundary: bool = True
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: list(FORBIDDEN_SOURCE_ROUTE_OUTPUTS)
    )

    @model_validator(mode="after")
    def _validate_gate(self) -> SourceQualityGate:
        if self.status not in {"pass", "blocked"}:
            raise ValueError("status must be pass or blocked")
        return self


class SourceQualityGateRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    route_package: SourceRoutePackage


def evaluate_source_quality_gate(
    request: SourceQualityGateRequest | Mapping[str, Any],
) -> SourceQualityGate:
    gate_request = (
        request
        if isinstance(request, SourceQualityGateRequest)
        else SourceQualityGateRequest.model_validate(request)
    )
    route_package = gate_request.route_package

    accepted_source_refs: list[str] = []
    rejected_source_refs: list[str] = []
    background_only_source_refs: list[str] = []
    method_evidence_source_refs: list[str] = []
    parameter_evidence_source_refs: list[str] = []

    for candidate in route_package.source_candidates:
        source_ref = str(candidate["source_ref"])
        source_type = str(candidate["source_type"]).lower()
        evidence_role = str(candidate.get("evidence_role", "background")).lower()
        background_only = source_type in _BACKGROUND_ONLY_SOURCE_TYPES
        if background_only:
            background_only_source_refs.append(source_ref)
            if evidence_role in {"method", "parameter"}:
                rejected_source_refs.append(source_ref)
            continue
        accepted_source_refs.append(source_ref)
        if evidence_role == "method":
            method_evidence_source_refs.append(source_ref)
        if evidence_role == "parameter" and source_type in _PARAMETER_EVIDENCE_SOURCE_TYPES:
            parameter_evidence_source_refs.append(source_ref)

    quality_flags = _quality_flags(
        rejected_source_refs=rejected_source_refs,
        background_only_source_refs=background_only_source_refs,
        parameter_evidence_source_refs=parameter_evidence_source_refs,
    )
    status = "blocked" if "background_only_parameter_source_rejected" in quality_flags else "pass"
    if "parameter_evidence_gap" in quality_flags:
        status = "blocked"
    return SourceQualityGate(
        gate_id=f"source-quality.{route_package.route_id}",
        route_package_ref=route_package.route_id,
        status=status,
        accepted_source_refs=accepted_source_refs,
        rejected_source_refs=rejected_source_refs,
        background_only_source_refs=background_only_source_refs,
        method_evidence_source_refs=method_evidence_source_refs,
        parameter_evidence_source_refs=parameter_evidence_source_refs,
        quality_flags=quality_flags,
    )


def _quality_flags(
    *,
    rejected_source_refs: list[str],
    background_only_source_refs: list[str],
    parameter_evidence_source_refs: list[str],
) -> list[str]:
    flags: list[str] = []
    if rejected_source_refs and background_only_source_refs:
        flags.append("background_only_parameter_source_rejected")
    if parameter_evidence_source_refs:
        flags.append("parameter_evidence_available")
    else:
        flags.append("parameter_evidence_gap")
    return flags
