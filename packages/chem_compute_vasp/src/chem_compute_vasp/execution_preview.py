from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from chem_compute_vasp.preflight import VaspLocalPreflightPackage
from chem_compute_vasp.task_families import ForbiddenSideEffectError


class VaspExecutionPreview(BaseModel):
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
    def enforce_execution_preview_boundary(self) -> VaspExecutionPreview:
        if self.scheduler_submit_permitted:
            raise ForbiddenSideEffectError(
                "VASP execution preview cannot permit scheduler submission"
            )
        if self.remote_mutation_permitted:
            raise ForbiddenSideEffectError(
                "VASP execution preview cannot permit remote mutation"
            )
        if self.runner_dispatch_permitted:
            raise ForbiddenSideEffectError(
                "VASP execution preview cannot permit runner dispatch"
            )
        if self.rejected_remote_execution is not True:
            raise ForbiddenSideEffectError(
                "VASP execution preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise ForbiddenSideEffectError(
                "VASP execution preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP execution preview must stay at P0")
        if self.evidence_level != "dry_run":
            raise ForbiddenSideEffectError("VASP execution preview evidence must be dry_run")
        return self


def build_vasp_execution_preview(
    preflight: VaspLocalPreflightPackage,
) -> VaspExecutionPreview:
    blockers = list(
        dict.fromkeys(
            [
                *preflight.blockers,
                "real_compute_authorization_required_before_submit",
            ]
        )
    )
    return VaspExecutionPreview(
        descriptor_id=f"vasp-execution-preview.{preflight.task_id}",
        task_id=preflight.task_id,
        preflight_ref=preflight.preflight_id,
        command_preview=[
            f"blocked: VASP execution preview for {preflight.task_id}",
            "blocked: final inputs are not approved",
            "blocked: no scheduler submission without real compute authorization",
        ],
        expected_artifact_roles=[
            "INCAR",
            "KPOINTS",
            "POSCAR",
            "POTCAR",
            "stdout_log",
            "stderr_log",
            "OSZICAR",
            "OUTCAR",
        ],
        blockers=blockers,
        next_actions=[
            "resolve_final_input_and_potcar_gates",
            "record_compute_authorization_before_submit",
            "use_core_runner_ports_only_after_authorization",
        ],
    )
