from __future__ import annotations

from chem_compute_core.contracts import GateResult, GateStatus, Severity
from pydantic import BaseModel, Field, model_validator

from chem_compute_vasp.input_compile import VaspFinalInputMaterializationPreflight
from chem_compute_vasp.structure_ops import VaspStructurePreview
from chem_compute_vasp.task_families import ForbiddenSideEffectError


class VaspLocalPreflightPackage(BaseModel):
    preflight_id: str
    task_id: str
    structure_preview_ref: str
    input_preflight_ref: str
    gates: list[GateResult] = Field(min_length=1)
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    preflight_passed: bool = False
    ready_for_authorization: bool = False
    runner_dispatch_permitted: bool = False
    filesystem_materialized: bool = False
    final_input_approved: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"

    @model_validator(mode="after")
    def enforce_preflight_boundary(self) -> VaspLocalPreflightPackage:
        if self.preflight_passed and self.blockers:
            raise ForbiddenSideEffectError("blocked VASP preflight cannot pass")
        if self.ready_for_authorization:
            raise ForbiddenSideEffectError(
                "VASP local preflight cannot grant authorization readiness"
            )
        if self.runner_dispatch_permitted:
            raise ForbiddenSideEffectError(
                "VASP local preflight cannot permit runner dispatch"
            )
        if self.filesystem_materialized:
            raise ForbiddenSideEffectError("VASP local preflight must not materialize")
        if self.final_input_approved:
            raise ForbiddenSideEffectError(
                "VASP local preflight cannot approve final inputs"
            )
        if self.rejected_remote_execution is not True:
            raise ForbiddenSideEffectError(
                "VASP local preflight must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise ForbiddenSideEffectError(
                "VASP local preflight cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP local preflight must stay at P0")
        if self.evidence_level != "dry_run":
            raise ForbiddenSideEffectError("VASP local preflight evidence must be dry_run")
        return self


def evaluate_vasp_local_preflight(
    *,
    structure_preview: VaspStructurePreview,
    input_preflight: VaspFinalInputMaterializationPreflight,
) -> VaspLocalPreflightPackage:
    structure_gate = _structure_gate(structure_preview)
    gates = [
        structure_gate,
        input_preflight.final_input_gate,
        input_preflight.potcar_policy_gate,
        input_preflight.filesystem_authorization_gate,
    ]
    blockers = list(
        dict.fromkeys(
            [
                *structure_preview.blockers,
                *input_preflight.blockers,
            ]
        )
    )
    next_actions = list(
        dict.fromkeys(
            [
                *structure_preview.next_actions,
                *input_preflight.next_actions,
                "do_not_submit_until_real_compute_authorization_is_logged",
            ]
        )
    )
    return VaspLocalPreflightPackage(
        preflight_id=f"vasp-local-preflight.{input_preflight.task_id}",
        task_id=input_preflight.task_id,
        structure_preview_ref=structure_preview.preview_id,
        input_preflight_ref=input_preflight.preflight_id,
        gates=gates,
        blockers=blockers,
        next_actions=next_actions,
        preflight_passed=all(gate.status == GateStatus.PASS for gate in gates)
        and not blockers,
        ready_for_authorization=False,
        runner_dispatch_permitted=False,
        filesystem_materialized=False,
        final_input_approved=False,
    )


def _structure_gate(preview: VaspStructurePreview) -> GateResult:
    if preview.structure_preview_ready:
        return GateResult(
            gate_id="vasp.structure_preview.periodic_structure",
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="VASP periodic structure preview has required local refs.",
            evidence_refs=[preview.preview_id],
        )
    return GateResult(
        gate_id="vasp.structure_preview.periodic_structure",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="VASP structure preview is blocked before input preflight.",
        evidence_refs=[preview.preview_id],
        blockers=list(preview.blockers),
        recommendations=["return to structure review before VASP preflight"],
    )
