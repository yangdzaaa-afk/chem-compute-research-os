from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, Field, model_validator


class QualificationBoundaryError(ValueError):
    """Raised when an intake result would exceed its local preview boundary."""


class ForbiddenSideEffectError(RuntimeError):
    """Raised when task-family intake attempts forbidden execution side effects."""


class VaspTaskFamily(StrEnum):
    ADSORPTION = "adsorption"
    DEFECT = "defect"
    NEB = "neb"
    AIMD = "aimd"
    RELAXATION = "relaxation"
    STATIC = "static"
    REVIEW_REQUIRED = "review_required"
    UNSUPPORTED = "unsupported"


class VaspTaskFamilyIntakeRequest(BaseModel):
    request_id: str
    goal_summary: str
    mission_ref: str | None = None
    target_system: dict[str, object] = Field(default_factory=dict)
    requested_properties: list[str] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> VaspTaskFamilyIntakeRequest:
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(self.goal_summary, "goal_summary")
        return self


class VaspTaskFamilyDecision(BaseModel):
    decision_id: str
    request_id: str
    task_family: VaspTaskFamily
    candidate_families: list[VaspTaskFamily]
    required_inputs: list[str]
    unsupported_reasons: list[str] = Field(default_factory=list)
    rejected_remote_execution: bool = True
    review_required: bool = False
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_refs: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_boundary(self) -> VaspTaskFamilyDecision:
        _require_non_empty(self.decision_id, "decision_id")
        _require_non_empty(self.request_id, "request_id")
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP task-family intake cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP task-family intake must stay at P0")
        if self.rejected_remote_execution is not True:
            raise ForbiddenSideEffectError(
                "VASP task-family intake must reject remote execution"
            )
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise ForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise ForbiddenSideEffectError("forbidden_side_effects boundary changed")
        return self


_FORBIDDEN_OUTPUTS: Final = {
    "RunHandle",
    "accepted_claim",
    "capability_promoted",
    "final_success",
    "remote_submit_receipt",
    "scientific_conclusion",
}

_FORBIDDEN_SIDE_EFFECTS: Final = {
    "capability_registry_promotion",
    "claim_release",
    "filesystem_write_outside_declared_temp_fixture",
    "ledger_mutation_without_authorization",
    "network_call",
    "remote_scheduler_submit",
}

_BASE_REQUIRED_INPUTS: Final = [
    "task_family",
    "periodic_structure",
    "method_profile",
]

_REQUIRED_INPUTS_BY_FAMILY: Final = {
    VaspTaskFamily.ADSORPTION: [*_BASE_REQUIRED_INPUTS, "surface_or_adsorbate_spec"],
    VaspTaskFamily.DEFECT: [*_BASE_REQUIRED_INPUTS, "defect_spec"],
    VaspTaskFamily.NEB: [*_BASE_REQUIRED_INPUTS, "endpoint_or_path_spec"],
    VaspTaskFamily.AIMD: [*_BASE_REQUIRED_INPUTS, "dynamics_protocol_spec"],
    VaspTaskFamily.RELAXATION: [*_BASE_REQUIRED_INPUTS, "relaxation_target_spec"],
    VaspTaskFamily.STATIC: [*_BASE_REQUIRED_INPUTS, "static_property_spec"],
    VaspTaskFamily.REVIEW_REQUIRED: ["task_family", "research_decision_scope"],
    VaspTaskFamily.UNSUPPORTED: ["task_family", "research_decision_scope"],
}

_KEYWORDS_BY_FAMILY: Final = {
    VaspTaskFamily.ADSORPTION: (
        "adsorb",
        "adsorption",
        "adsorbate",
        "binding site",
        "slab",
        "surface",
    ),
    VaspTaskFamily.DEFECT: (
        "defect",
        "dopant",
        "interstitial",
        "substitution",
        "vacancy",
    ),
    VaspTaskFamily.NEB: (
        "barrier",
        "diffusion",
        "migration",
        "neb",
        "transition path",
    ),
    VaspTaskFamily.AIMD: (
        "ab initio molecular dynamics",
        "aimd",
        "finite temperature dynamics",
        "molecular dynamics",
    ),
    VaspTaskFamily.RELAXATION: (
        "geometry optimization",
        "ionic relaxation",
        "optimize structure",
        "relax",
        "relaxation",
    ),
    VaspTaskFamily.STATIC: (
        "band structure",
        "density of states",
        "dos",
        "single point",
        "static",
    ),
}


def classify_vasp_task_family(
    request: VaspTaskFamilyIntakeRequest,
) -> VaspTaskFamilyDecision:
    matches = _candidate_families(request.goal_summary)
    if len(matches) == 1:
        family = matches[0]
        return VaspTaskFamilyDecision(
            decision_id=f"{request.request_id}.decision",
            request_id=request.request_id,
            task_family=family,
            candidate_families=matches,
            required_inputs=list(_REQUIRED_INPUTS_BY_FAMILY[family]),
            evidence_refs=_evidence_refs(request),
            next_actions=["continue_to_vasp_input_preview_after_research_decision_gate"],
        )

    if len(matches) > 1:
        return _review_required_decision(
            request=request,
            candidate_families=matches,
            unsupported_reasons=["multiple_vasp_task_family_candidates"],
        )

    return _review_required_decision(
        request=request,
        candidate_families=[],
        task_family=VaspTaskFamily.UNSUPPORTED,
        unsupported_reasons=["no_supported_vasp_task_family_signal"],
    )


def _candidate_families(goal_summary: str) -> list[VaspTaskFamily]:
    normalized = goal_summary.casefold()
    return [
        family
        for family, keywords in _KEYWORDS_BY_FAMILY.items()
        if any(keyword in normalized for keyword in keywords)
    ]


def _review_required_decision(
    *,
    request: VaspTaskFamilyIntakeRequest,
    candidate_families: list[VaspTaskFamily],
    unsupported_reasons: list[str],
    task_family: VaspTaskFamily = VaspTaskFamily.REVIEW_REQUIRED,
) -> VaspTaskFamilyDecision:
    return VaspTaskFamilyDecision(
        decision_id=f"{request.request_id}.decision",
        request_id=request.request_id,
        task_family=task_family,
        candidate_families=candidate_families,
        required_inputs=list(_REQUIRED_INPUTS_BY_FAMILY[task_family]),
        unsupported_reasons=unsupported_reasons,
        review_required=True,
        evidence_refs=_evidence_refs(request),
        next_actions=["return_to_research_decision_scope"],
    )


def _evidence_refs(request: VaspTaskFamilyIntakeRequest) -> list[str]:
    return [
        "SLICE-VASP-001",
        "capability.vasp.task_family_intake",
        *request.source_refs,
    ]


def _require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
