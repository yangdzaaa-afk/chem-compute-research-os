from __future__ import annotations

from chem_compute_core.contracts import GateResult, GateStatus, Severity
from pydantic import BaseModel, Field, model_validator

from chem_compute_md.protocol_compile import MdProtocolPreviewPackage
from chem_compute_md.task_families import (
    MdForbiddenSideEffectError,
    MdQualificationBoundaryError,
    require_non_empty,
)


class MdLocalPreflightPackage(BaseModel):
    preflight_id: str
    task_id: str
    protocol_preview_ref: str
    gates: list[GateResult] = Field(min_length=1)
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    preflight_passed: bool = False
    ready_for_authorization: bool = False
    runner_dispatch_permitted: bool = False
    filesystem_materialized: bool = False
    final_protocol_approved: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"

    @model_validator(mode="after")
    def enforce_preflight_boundary(self) -> MdLocalPreflightPackage:
        require_non_empty(self.preflight_id, "preflight_id")
        require_non_empty(self.task_id, "task_id")
        if self.preflight_passed and self.blockers:
            raise MdQualificationBoundaryError("blocked MD preflight cannot pass")
        if self.ready_for_authorization:
            raise MdQualificationBoundaryError(
                "MD local preflight cannot grant authorization readiness"
            )
        if self.runner_dispatch_permitted:
            raise MdForbiddenSideEffectError(
                "MD local preflight cannot permit runner dispatch"
            )
        if self.filesystem_materialized:
            raise MdForbiddenSideEffectError("MD local preflight must not materialize")
        if self.final_protocol_approved:
            raise MdQualificationBoundaryError(
                "MD local preflight cannot approve final protocols"
            )
        if self.rejected_remote_execution is not True:
            raise MdForbiddenSideEffectError(
                "MD local preflight must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise MdQualificationBoundaryError(
                "MD local preflight cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise MdForbiddenSideEffectError("MD local preflight must stay at P0")
        if self.evidence_level != "dry_run":
            raise MdQualificationBoundaryError(
                "MD local preflight evidence must remain dry_run"
            )
        return self


def evaluate_md_local_preflight(
    protocol_preview: MdProtocolPreviewPackage,
) -> MdLocalPreflightPackage:
    gates = [
        _system_gate(protocol_preview),
        _protocol_preview_gate(protocol_preview),
        _final_protocol_gate(protocol_preview),
        _real_compute_authorization_gate(protocol_preview),
    ]
    blockers = list(
        dict.fromkeys(
            [
                *protocol_preview.blockers,
                "final_protocol_approval_required_before_materialization",
                "real_compute_authorization_required_before_submit",
            ]
        )
    )
    return MdLocalPreflightPackage(
        preflight_id=f"md-local-preflight.{protocol_preview.request_id}",
        task_id=protocol_preview.request_id,
        protocol_preview_ref=protocol_preview.protocol_preview_id,
        gates=gates,
        blockers=blockers,
        next_actions=[
            "review_md_protocol_before_materialization",
            "record_compute_authorization_before_submit",
            "use_core_runner_ports_only_after_authorization",
        ],
        preflight_passed=all(gate.status == GateStatus.PASS for gate in gates)
        and not blockers,
    )


def _system_gate(protocol_preview: MdProtocolPreviewPackage) -> GateResult:
    return GateResult(
        gate_id=f"md.system_preview.{protocol_preview.request_id}",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="MD system preview supplied local topology and force-field refs.",
        evidence_refs=[protocol_preview.system_preview_ref],
    )


def _protocol_preview_gate(protocol_preview: MdProtocolPreviewPackage) -> GateResult:
    status = (
        GateStatus.PASS
        if protocol_preview.materialization_preview_ready
        else GateStatus.BLOCKED
    )
    return GateResult(
        gate_id=f"md.protocol_preview.{protocol_preview.request_id}",
        status=status,
        severity=Severity.INFO if status == GateStatus.PASS else Severity.HIGH,
        message=(
            "MD protocol preview produced a local materialization plan."
            if status == GateStatus.PASS
            else "MD protocol preview is blocked before materialization planning."
        ),
        evidence_refs=[protocol_preview.protocol_preview_id],
        blockers=list(protocol_preview.blockers),
    )


def _final_protocol_gate(protocol_preview: MdProtocolPreviewPackage) -> GateResult:
    return GateResult(
        gate_id=f"md.final_protocol.{protocol_preview.request_id}",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="MD final protocol approval is required before materialization.",
        evidence_refs=[protocol_preview.protocol_preview_id],
        blockers=["final_protocol_approval_required_before_materialization"],
        recommendations=["review force field, ensemble, timestep, and duration"],
    )


def _real_compute_authorization_gate(
    protocol_preview: MdProtocolPreviewPackage,
) -> GateResult:
    return GateResult(
        gate_id=f"md.real_compute_authorization.{protocol_preview.request_id}",
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message="MD runner dispatch requires logged real compute authorization.",
        evidence_refs=[protocol_preview.protocol_preview_id],
        blockers=["real_compute_authorization_required_before_submit"],
        recommendations=["create compute authorization before any MD backend run"],
    )
