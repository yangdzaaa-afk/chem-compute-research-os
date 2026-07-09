from __future__ import annotations

from typing import Final

from chem_compute_core.contracts import CanonicalStructure, EvidenceLevel
from pydantic import BaseModel, Field, model_validator

from chem_compute_vasp.task_families import (
    ForbiddenSideEffectError,
    QualificationBoundaryError,
    VaspTaskFamily,
    VaspTaskFamilyDecision,
)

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


class VaspStructurePreviewRequest(BaseModel):
    request_id: str
    research_decision_package_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str] = Field(min_length=1)
    task_family_decision: VaspTaskFamilyDecision
    canonical_structure: CanonicalStructure
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> VaspStructurePreviewRequest:
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(
            self.research_decision_package_ref, "research_decision_package_ref"
        )
        _require_non_empty(self.modeling_decision_ref, "modeling_decision_ref")
        _require_non_empty_list(
            self.parameter_decision_set_refs, "parameter_decision_set_refs"
        )
        _enforce_supported_decision(self.task_family_decision)
        return self


class VaspStructurePreview(BaseModel):
    preview_id: str
    request_id: str
    canonical_structure_ref: str
    task_family: VaspTaskFamily
    planned_structure_roles: list[str]
    research_decision_package_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str]
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    structure_preview_ready: bool = True
    structure_materialized: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    final_structure_approved: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    source_refs: list[str] = Field(default_factory=list)
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_preview_boundary(self) -> VaspStructurePreview:
        _require_non_empty(self.preview_id, "preview_id")
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(self.canonical_structure_ref, "canonical_structure_ref")
        if self.structure_materialized:
            raise ForbiddenSideEffectError("VASP structure preview must not materialize")
        if self.writes_files:
            raise ForbiddenSideEffectError("VASP structure preview must not write files")
        if self.creates_run_directory:
            raise ForbiddenSideEffectError(
                "VASP structure preview must not create a run directory"
            )
        if self.final_structure_approved:
            raise QualificationBoundaryError(
                "VASP structure preview cannot approve final structures"
            )
        if self.rejected_remote_execution is not True:
            raise ForbiddenSideEffectError(
                "VASP structure preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP structure preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP structure preview must stay at P0")
        if self.evidence_level != EvidenceLevel.DRY_RUN:
            raise QualificationBoundaryError(
                "VASP structure preview evidence must remain dry_run"
            )
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise ForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise ForbiddenSideEffectError("forbidden_side_effects boundary changed")
        if self.blockers and self.structure_preview_ready:
            raise QualificationBoundaryError(
                "blocked VASP structure previews cannot be marked ready"
            )
        return self


def build_vasp_structure_preview(
    request: VaspStructurePreviewRequest,
) -> VaspStructurePreview:
    structure = request.canonical_structure
    blockers: list[str] = []
    warnings: list[str] = []
    if structure.cell_ref is None:
        blockers.append("periodic_cell_ref_required")
    if structure.representation_kind not in {
        "periodic_structure",
        "surface",
        "slab",
    }:
        warnings.append("canonical_structure_representation_requires_vasp_review")

    roles = _planned_structure_roles(request)
    return VaspStructurePreview(
        preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        canonical_structure_ref=structure.canonical_object_id,
        task_family=request.task_family_decision.task_family,
        planned_structure_roles=roles,
        research_decision_package_ref=request.research_decision_package_ref,
        modeling_decision_ref=request.modeling_decision_ref,
        parameter_decision_set_refs=list(request.parameter_decision_set_refs),
        blockers=blockers,
        warnings=warnings,
        next_actions=_next_actions(blockers),
        structure_preview_ready=not blockers,
        source_refs=list(request.source_refs),
    )


def _planned_structure_roles(request: VaspStructurePreviewRequest) -> list[str]:
    roles = [request.canonical_structure.representation_kind]
    extra_inputs = [
        item
        for item in request.task_family_decision.required_inputs
        if item
        not in {
            "task_family",
            "periodic_structure",
            "method_profile",
        }
    ]
    return list(dict.fromkeys([*roles, *extra_inputs]))


def _next_actions(blockers: list[str]) -> list[str]:
    if blockers:
        return ["return_to_structure_review_before_vasp_preflight"]
    return [
        "continue_to_vasp_input_preflight",
        "keep_final_structure_approval_disabled_until_method_gate",
    ]


def _enforce_supported_decision(decision: VaspTaskFamilyDecision) -> None:
    if decision.review_required:
        raise QualificationBoundaryError(
            "VASP structure preview requires a resolved task-family decision"
        )
    if decision.task_family in {
        VaspTaskFamily.REVIEW_REQUIRED,
        VaspTaskFamily.UNSUPPORTED,
    }:
        raise QualificationBoundaryError(
            "VASP structure preview requires a supported task family"
        )
    if decision.rejected_remote_execution is not True:
        raise ForbiddenSideEffectError(
            "VASP structure preview requires task-family intake to reject remote execution"
        )
    if decision.side_effect_level != "P0":
        raise ForbiddenSideEffectError("VASP structure preview must stay at P0")
    if decision.qualification_ceiling != "fixture_validated_only":
        raise QualificationBoundaryError(
            "VASP structure preview cannot exceed fixture_validated_only"
        )


def _require_non_empty(value: str | None, field_name: str) -> None:
    if value is None or not value.strip():
        raise ValueError(f"{field_name} is required")


def _require_non_empty_list(values: list[str], field_name: str) -> None:
    if not values or any(not value.strip() for value in values):
        raise ValueError(f"{field_name} must contain at least one non-empty ref")
