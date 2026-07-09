from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from chem_compute_gaussian.molecule_ops import GaussianForbiddenSideEffectError
from chem_compute_gaussian.preflight import GaussianLocalPreflightPackage


class GaussianExecutionPreview(BaseModel):
    execution_preview_id: str
    preflight_ref: str
    route_preview_ref: str
    expected_artifact_roles: list[str] = Field(min_length=1)
    command_preview: list[str] = Field(min_length=1)
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    scheduler_submit_permitted: bool = False
    remote_mutation_permitted: bool = False
    runner_dispatch_permitted: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"

    @model_validator(mode="after")
    def enforce_execution_boundary(self) -> GaussianExecutionPreview:
        if self.scheduler_submit_permitted:
            raise GaussianForbiddenSideEffectError(
                "Gaussian execution preview cannot permit scheduler submit"
            )
        if self.remote_mutation_permitted:
            raise GaussianForbiddenSideEffectError(
                "Gaussian execution preview cannot permit remote mutation"
            )
        if self.runner_dispatch_permitted:
            raise GaussianForbiddenSideEffectError(
                "Gaussian execution preview cannot permit runner dispatch"
            )
        if self.rejected_remote_execution is not True:
            raise GaussianForbiddenSideEffectError(
                "Gaussian execution preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise GaussianForbiddenSideEffectError(
                "Gaussian execution preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise GaussianForbiddenSideEffectError(
                "Gaussian execution preview must stay at P0"
            )
        if self.evidence_level != "dry_run":
            raise GaussianForbiddenSideEffectError(
                "Gaussian execution preview evidence must be dry_run"
            )
        return self


def build_gaussian_execution_preview(
    preflight: GaussianLocalPreflightPackage,
) -> GaussianExecutionPreview:
    return GaussianExecutionPreview(
        execution_preview_id=f"gaussian-execution-preview.{preflight.preflight_id}",
        preflight_ref=preflight.preflight_id,
        route_preview_ref=preflight.route_preview_ref,
        expected_artifact_roles=[
            "gjf_input",
            "gaussian_log",
            "checkpoint",
            "formatted_checkpoint",
            "stdout_log",
            "stderr_log",
        ],
        command_preview=[
            "g16 < input.gjf > input.log (blocked: final input approval and real "
            "compute authorization required)"
        ],
        blockers=[
            *preflight.blockers,
            "gaussian_runtime_probe_required_before_submit",
        ],
        next_actions=[
            *preflight.next_actions,
            "run only under an approved runner profile after authorization",
        ],
    )
