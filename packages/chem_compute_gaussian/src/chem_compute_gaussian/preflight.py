from __future__ import annotations

from chem_compute_core.contracts import GateResult, GateStatus, Severity
from pydantic import BaseModel, Field, model_validator

from chem_compute_gaussian.input_preview import GaussianInputPreviewPackage
from chem_compute_gaussian.molecule_ops import GaussianForbiddenSideEffectError


class GaussianLocalPreflightPackage(BaseModel):
    preflight_id: str
    input_preview_ref: str
    route_preview_ref: str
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
    def enforce_preflight_boundary(self) -> GaussianLocalPreflightPackage:
        if self.preflight_passed and self.blockers:
            raise GaussianForbiddenSideEffectError("blocked Gaussian preflight cannot pass")
        if self.ready_for_authorization:
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight cannot grant authorization readiness"
            )
        if self.runner_dispatch_permitted:
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight cannot permit runner dispatch"
            )
        if self.filesystem_materialized:
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight must not materialize files"
            )
        if self.final_input_approved:
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight cannot approve final inputs"
            )
        if self.rejected_remote_execution is not True:
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight must stay at P0"
            )
        if self.evidence_level != "dry_run":
            raise GaussianForbiddenSideEffectError(
                "Gaussian local preflight evidence must be dry_run"
            )
        return self


def evaluate_gaussian_local_preflight(
    input_preview: GaussianInputPreviewPackage,
) -> GaussianLocalPreflightPackage:
    gates = [
        _molecule_gate(input_preview),
        _route_gate(input_preview),
        _final_input_gate(input_preview),
        _compute_authorization_gate(input_preview),
    ]
    blockers = list(
        dict.fromkeys(
            [
                *input_preview.blockers,
                "final_input_approval_required_before_materialization",
                "real_compute_authorization_required_before_submit",
            ]
        )
    )
    next_actions = list(
        dict.fromkeys(
            [
                *input_preview.next_actions,
                "record_real_compute_authorization_before_gaussian_submit",
                "keep_scheduler_submit_disabled_until_authorized",
            ]
        )
    )
    return GaussianLocalPreflightPackage(
        preflight_id=f"gaussian-local-preflight.{input_preview.input_preview_id}",
        input_preview_ref=input_preview.input_preview_id,
        route_preview_ref=input_preview.route_preview_ref,
        gates=gates,
        blockers=blockers,
        next_actions=next_actions,
        preflight_passed=all(gate.status == GateStatus.PASS for gate in gates)
        and not blockers,
    )


def _molecule_gate(input_preview: GaussianInputPreviewPackage) -> GateResult:
    if input_preview.gjf_preview_ready:
        return GateResult(
            gate_id="gaussian.molecule_preview.charge_spin",
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="Gaussian molecule preview has local charge and spin refs.",
            evidence_refs=[input_preview.molecule_preview_ref],
        )
    return GateResult(
        gate_id="gaussian.molecule_preview.charge_spin",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="Gaussian molecule preview is blocked before input preview.",
        evidence_refs=[input_preview.molecule_preview_ref],
        blockers=list(input_preview.blockers),
    )


def _route_gate(input_preview: GaussianInputPreviewPackage) -> GateResult:
    return GateResult(
        gate_id="gaussian.route_preview.local",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="Gaussian route preview is local and non-submittable.",
        evidence_refs=[input_preview.route_preview_ref],
    )


def _final_input_gate(input_preview: GaussianInputPreviewPackage) -> GateResult:
    return GateResult(
        gate_id="gaussian.input.final_approval",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="Gaussian final input materialization is not approved in local preview.",
        evidence_refs=[input_preview.input_preview_id],
        blockers=["final_input_approval_required_before_materialization"],
        recommendations=["freeze GJF input only after method and authorization gates"],
    )


def _compute_authorization_gate(input_preview: GaussianInputPreviewPackage) -> GateResult:
    return GateResult(
        gate_id="gaussian.compute_authorization.submit",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="Gaussian submit is blocked until real compute authorization exists.",
        evidence_refs=[input_preview.input_preview_id],
        blockers=["real_compute_authorization_required_before_submit"],
        recommendations=["create compute authorization record before runner dispatch"],
    )
