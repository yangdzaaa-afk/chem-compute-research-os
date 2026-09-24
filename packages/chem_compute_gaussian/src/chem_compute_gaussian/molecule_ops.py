from __future__ import annotations

from typing import Final

from chem_compute_core.contracts import (
    CanonicalMolecule,
    EngineFamily,
    EvidenceLevel,
    ScientificDecisionContext,
)
from pydantic import BaseModel, Field, model_validator

from chem_compute_gaussian.route_compile import GaussianRoutePreview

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


class GaussianBoundaryError(ValueError):
    """Raised when a Gaussian local preview crosses its allowed boundary."""


class GaussianForbiddenSideEffectError(GaussianBoundaryError):
    """Raised when a Gaussian local preview implies a side effect."""


class GaussianQualificationBoundaryError(GaussianBoundaryError):
    """Raised when a Gaussian local preview overstates evidence qualification."""


class GaussianMoleculePreviewRequest(BaseModel):
    request_id: str
    research_decision_package_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str] = Field(min_length=1)
    route_preview: GaussianRoutePreview
    canonical_molecule: CanonicalMolecule
    source_refs: list[str] = Field(default_factory=list)
    decision_context: ScientificDecisionContext | None = None

    @model_validator(mode="after")
    def validate_request(self) -> GaussianMoleculePreviewRequest:
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(
            self.research_decision_package_ref,
            "research_decision_package_ref",
        )
        _require_non_empty(self.modeling_decision_ref, "modeling_decision_ref")
        _require_non_empty_list(
            self.parameter_decision_set_refs,
            "parameter_decision_set_refs",
        )
        if (
            self.route_preview.research_decision_package_ref
            != self.research_decision_package_ref
        ):
            raise GaussianQualificationBoundaryError(
                "Gaussian molecule preview requires the route preview to consume the "
                "same research decision package"
            )
        if self.route_preview.remote_submit_permitted:
            raise GaussianForbiddenSideEffectError(
                "Gaussian molecule preview requires a non-submittable route preview"
            )
        if self.route_preview.side_effect_level != "P0":
            raise GaussianForbiddenSideEffectError(
                "Gaussian molecule preview must stay at P0"
            )
        if self.route_preview.qualification_ceiling != "fixture_validated_only":
            raise GaussianQualificationBoundaryError(
                "Gaussian molecule preview cannot exceed fixture_validated_only"
            )
        if self.decision_context is not None:
            self.decision_context.validate_engine_bindings(
                research_decision_package_ref=self.research_decision_package_ref,
                method_decision_ref=self.route_preview.method_decision_ref,
                modeling_decision_ref=self.modeling_decision_ref,
                parameter_decision_set_refs=self.parameter_decision_set_refs,
            )
            self.decision_context.require_decision_consumption(EngineFamily.GAUSSIAN)
        return self


class GaussianMoleculePreview(BaseModel):
    preview_id: str
    request_id: str
    canonical_molecule_ref: str
    route_preview_ref: str
    research_decision_package_ref: str
    task_graph_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str]
    method_decision_ref: str
    method_profile_ref: str
    method_profile_engine_family: EngineFamily
    method_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    job_type: str
    route_lines: list[str] = Field(min_length=1)
    charge: int
    spin_multiplicity: int
    planned_molecule_roles: list[str]
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    molecule_preview_ready: bool = True
    geometry_materialized: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    final_molecule_approved: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    source_refs: list[str] = Field(default_factory=list)
    coordinate_ref: str | None = None
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )
    decision_context: ScientificDecisionContext | None = None

    @model_validator(mode="after")
    def enforce_preview_boundary(self) -> GaussianMoleculePreview:
        _require_non_empty(self.preview_id, "preview_id")
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(self.canonical_molecule_ref, "canonical_molecule_ref")
        _require_non_empty(self.method_decision_ref, "method_decision_ref")
        _require_non_empty(self.method_profile_ref, "method_profile_ref")
        if self.method_profile_engine_family != EngineFamily.GAUSSIAN:
            raise ValueError("Gaussian molecule preview requires a Gaussian method profile")
        if self.geometry_materialized:
            raise GaussianForbiddenSideEffectError(
                "Gaussian molecule preview must not materialize geometry"
            )
        if self.writes_files:
            raise GaussianForbiddenSideEffectError(
                "Gaussian molecule preview must not write files"
            )
        if self.creates_run_directory:
            raise GaussianForbiddenSideEffectError(
                "Gaussian molecule preview must not create a run directory"
            )
        if self.final_molecule_approved:
            raise GaussianQualificationBoundaryError(
                "Gaussian molecule preview cannot approve final molecules"
            )
        if self.rejected_remote_execution is not True:
            raise GaussianForbiddenSideEffectError(
                "Gaussian molecule preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise GaussianQualificationBoundaryError(
                "Gaussian molecule preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise GaussianForbiddenSideEffectError(
                "Gaussian molecule preview must stay at P0"
            )
        if self.evidence_level != EvidenceLevel.DRY_RUN:
            raise GaussianQualificationBoundaryError(
                "Gaussian molecule preview evidence must remain dry_run"
            )
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise GaussianForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise GaussianForbiddenSideEffectError(
                "forbidden_side_effects boundary changed"
            )
        if self.blockers and self.molecule_preview_ready:
            raise GaussianQualificationBoundaryError(
                "blocked Gaussian molecule previews cannot be marked ready"
            )
        return self


def build_gaussian_molecule_preview(
    request: GaussianMoleculePreviewRequest,
) -> GaussianMoleculePreview:
    molecule = request.canonical_molecule
    blockers: list[str] = []
    warnings: list[str] = []
    if molecule.representation_kind != "molecule":
        blockers.append("canonical_molecule_representation_required")
    if molecule.cell_ref is not None:
        warnings.append("periodic_cell_ref_ignored_for_gaussian_molecule_preview")
    if molecule.spin_multiplicity < 1:
        blockers.append("spin_multiplicity_must_be_positive")

    return GaussianMoleculePreview(
        preview_id=f"{request.request_id}.preview",
        request_id=request.request_id,
        canonical_molecule_ref=molecule.canonical_object_id,
        route_preview_ref=request.route_preview.preview_id,
        research_decision_package_ref=request.research_decision_package_ref,
        task_graph_ref=request.route_preview.task_graph_ref,
        modeling_decision_ref=request.modeling_decision_ref,
        parameter_decision_set_refs=list(request.parameter_decision_set_refs),
        method_decision_ref=request.route_preview.method_decision_ref,
        method_profile_ref=request.route_preview.method_profile_ref,
        method_profile_engine_family=request.route_preview.method_profile_engine_family,
        method_profile_sha256=request.route_preview.method_profile_sha256,
        job_type=request.route_preview.job_type.value,
        route_lines=list(request.route_preview.route_lines),
        charge=molecule.charge,
        spin_multiplicity=molecule.spin_multiplicity,
        planned_molecule_roles=_planned_molecule_roles(request),
        blockers=blockers,
        warnings=warnings,
        next_actions=_next_actions(blockers),
        molecule_preview_ready=not blockers,
        source_refs=list(request.source_refs),
        coordinate_ref=molecule.coordinate_ref.ref_id,
        decision_context=request.decision_context,
    )


def _planned_molecule_roles(request: GaussianMoleculePreviewRequest) -> list[str]:
    molecule = request.canonical_molecule
    return [
        molecule.representation_kind,
        "charge_spin_resolved",
        f"{request.route_preview.job_type.value}_route_preview",
    ]


def _next_actions(blockers: list[str]) -> list[str]:
    if blockers:
        return ["return_to_molecule_review_before_gaussian_input_preview"]
    return [
        "continue_to_gaussian_input_preview",
        "keep_final_molecule_approval_disabled_until_method_gate",
    ]


def _require_non_empty(value: str | None, field_name: str) -> None:
    if value is None or not value.strip():
        raise ValueError(f"{field_name} is required")


def _require_non_empty_list(values: list[str], field_name: str) -> None:
    if not values or any(not value.strip() for value in values):
        raise ValueError(f"{field_name} must contain at least one non-empty ref")
