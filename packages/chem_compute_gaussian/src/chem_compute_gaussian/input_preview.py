from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from chem_compute_gaussian.molecule_ops import (
    GaussianForbiddenSideEffectError,
    GaussianMoleculePreview,
    GaussianQualificationBoundaryError,
)


class GaussianInputPreviewPackage(BaseModel):
    input_preview_id: str
    molecule_preview_ref: str
    route_preview_ref: str
    research_decision_package_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str]
    task_graph_ref: str
    route_lines: list[str] = Field(min_length=1)
    input_sections: list[str] = Field(min_length=1)
    charge_multiplicity_line: str
    geometry_source_ref: str
    link0_intent: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    gjf_preview_ready: bool = True
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: [
            "RunHandle",
            "accepted_claim",
            "capability_promoted",
            "final_success",
            "remote_submit_receipt",
            "scientific_conclusion",
        ]
    )

    @model_validator(mode="after")
    def enforce_input_preview_boundary(self) -> GaussianInputPreviewPackage:
        if self.writes_files:
            raise GaussianForbiddenSideEffectError(
                "Gaussian input preview must not write files"
            )
        if self.creates_run_directory:
            raise GaussianForbiddenSideEffectError(
                "Gaussian input preview must not create a run directory"
            )
        if self.final_input_approved:
            raise GaussianQualificationBoundaryError(
                "Gaussian input preview cannot approve final inputs"
            )
        if self.rejected_remote_execution is not True:
            raise GaussianForbiddenSideEffectError(
                "Gaussian input preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise GaussianQualificationBoundaryError(
                "Gaussian input preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise GaussianForbiddenSideEffectError(
                "Gaussian input preview must stay at P0"
            )
        if self.evidence_level != "dry_run":
            raise GaussianQualificationBoundaryError(
                "Gaussian input preview evidence must stay dry_run"
            )
        if self.blockers and self.gjf_preview_ready:
            raise GaussianQualificationBoundaryError(
                "blocked Gaussian input previews cannot be marked ready"
            )
        return self


def build_gaussian_input_preview(
    molecule_preview: GaussianMoleculePreview,
) -> GaussianInputPreviewPackage:
    blockers = list(molecule_preview.blockers)
    next_actions = list(
        dict.fromkeys(
            [
                *molecule_preview.next_actions,
                "bind_checkpoint_and_resource_policy_before_final_gjf_materialization",
                "do_not_write_gjf_until_final_input_approval_is_recorded",
            ]
        )
    )
    return GaussianInputPreviewPackage(
        input_preview_id=f"gaussian-input-preview.{molecule_preview.request_id}",
        molecule_preview_ref=molecule_preview.preview_id,
        route_preview_ref=molecule_preview.route_preview_ref,
        research_decision_package_ref=molecule_preview.research_decision_package_ref,
        modeling_decision_ref=molecule_preview.modeling_decision_ref,
        parameter_decision_set_refs=list(molecule_preview.parameter_decision_set_refs),
        task_graph_ref=molecule_preview.task_graph_ref,
        route_lines=list(molecule_preview.route_lines),
        input_sections=[
            "link0",
            "route",
            "title",
            "charge_multiplicity",
            "molecule_geometry_ref",
        ],
        charge_multiplicity_line=(
            f"{molecule_preview.charge} {molecule_preview.spin_multiplicity}"
        ),
        geometry_source_ref=molecule_preview.coordinate_ref or "",
        link0_intent=[
            "checkpoint_policy_required_before_final_input",
            "resource_envelope_required_before_submit",
        ],
        blockers=blockers,
        next_actions=next_actions,
        gjf_preview_ready=not blockers,
    )
