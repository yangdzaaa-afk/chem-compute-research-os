from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from chem_compute_md.preflight import MdLocalPreflightPackage
from chem_compute_md.task_families import (
    MdForbiddenSideEffectError,
    MdQualificationBoundaryError,
    require_non_empty,
)


class MdExecutionPreview(BaseModel):
    descriptor_id: str
    task_id: str
    preflight_ref: str
    command_preview: list[str] = Field(default_factory=list)
    expected_artifact_roles: list[str] = Field(default_factory=list)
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
    def enforce_execution_preview_boundary(self) -> MdExecutionPreview:
        require_non_empty(self.descriptor_id, "descriptor_id")
        require_non_empty(self.task_id, "task_id")
        if self.scheduler_submit_permitted:
            raise MdForbiddenSideEffectError(
                "MD execution preview cannot permit scheduler submission"
            )
        if self.remote_mutation_permitted:
            raise MdForbiddenSideEffectError(
                "MD execution preview cannot permit remote mutation"
            )
        if self.runner_dispatch_permitted:
            raise MdForbiddenSideEffectError(
                "MD execution preview cannot permit runner dispatch"
            )
        if self.rejected_remote_execution is not True:
            raise MdForbiddenSideEffectError(
                "MD execution preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise MdQualificationBoundaryError(
                "MD execution preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise MdForbiddenSideEffectError("MD execution preview must stay at P0")
        if self.evidence_level != "dry_run":
            raise MdQualificationBoundaryError(
                "MD execution preview evidence must remain dry_run"
            )
        return self


def build_md_execution_preview(preflight: MdLocalPreflightPackage) -> MdExecutionPreview:
    blockers = list(
        dict.fromkeys(
            [
                *preflight.blockers,
                "real_compute_authorization_required_before_submit",
            ]
        )
    )
    return MdExecutionPreview(
        descriptor_id=f"md-execution-preview.{preflight.task_id}",
        task_id=preflight.task_id,
        preflight_ref=preflight.preflight_id,
        command_preview=[
            f"blocked: MD execution preview for {preflight.task_id}",
            "blocked: final protocol is not approved",
            "blocked: no scheduler submission without real compute authorization",
        ],
        expected_artifact_roles=[
            "topology",
            "trajectory",
            "energy_log",
            "checkpoint",
            "metrics_summary",
        ],
        blockers=blockers,
        next_actions=[
            "resolve_protocol_and_authorization_gates",
            "record_compute_authorization_before_submit",
            "collect_trajectory_artifacts_only_after_authorized_execution",
        ],
    )
