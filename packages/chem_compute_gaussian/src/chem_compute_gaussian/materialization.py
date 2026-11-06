from __future__ import annotations

import os
import shutil
import tempfile
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from chem_compute_core.authorization import (
    AuthorizationTicketModel,
    SideEffectLevel,
    validate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import (
    ComputeAuthorization,
    DomainRef,
    GateResult,
    GateStatus,
    Severity,
)
from chem_compute_core.final_input_approval import FinalInputApprovalDecision
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_gaussian.final_input_approval import (
    validate_gaussian_rendered_final_input_approval,
)
from chem_compute_gaussian.input_preview import (
    GaussianGjfRenderingReceipt,
    GaussianInputPreviewPackage,
)
from chem_compute_gaussian.molecule_ops import GaussianQualificationBoundaryError

GAUSSIAN_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION = (
    "chem_compute_gaussian.final_input_materialization.v1"
)
_MATERIALIZATION_ACTION = "gaussian.input.materialize"
_GAUSSIAN_PLUGIN_ID = "gaussian.default"
_INPUT_NAME = "input.gjf"


class GaussianInputMaterializationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    materialization_id: str = Field(min_length=1)
    input_preview: GaussianInputPreviewPackage
    rendered_input: GaussianGjfRenderingReceipt
    final_input_approval: FinalInputApprovalDecision | None = None
    authorization: ComputeAuthorization
    workdir: Path
    authorized_workdir: Path

    @model_validator(mode="after")
    def validate_request(self) -> GaussianInputMaterializationRequest:
        if not self.materialization_id.strip():
            raise ValueError("materialization_id is required")
        if not self.workdir.is_absolute() or not self.authorized_workdir.is_absolute():
            raise ValueError("Gaussian materialization paths must be absolute")
        return self


class GaussianMaterializedInputFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    relative_path: str = _INPUT_NAME
    absolute_path: Path
    role: str = "gjf_input"
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    byte_size: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_file(self) -> GaussianMaterializedInputFile:
        if self.relative_path != _INPUT_NAME:
            raise ValueError("Gaussian materialization supports exactly input.gjf")
        if not self.absolute_path.is_absolute():
            raise ValueError("absolute_path must be absolute")
        return self


class GaussianInputMaterializationReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = GAUSSIAN_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION
    receipt_id: str
    materialization_id: str
    rendered_input_ref: str
    final_input_approval_ref: DomainRef
    authorization_ref: DomainRef
    authorization_gate: GateResult
    final_input_gate: GateResult
    filesystem_gate: GateResult
    workdir: Path
    files: list[GaussianMaterializedInputFile] = Field(min_length=1)
    filesystem_materialized: bool = True
    readback_verified: bool = True
    remote_mutation_permitted: bool = False
    runner_dispatch_permitted: bool = False
    scientific_success: bool = False
    claim_release_performed: bool = False
    capability_promotion_performed: bool = False
    qualification_ceiling: str = "authorized_local_materialization"
    evidence_level: str = "authorized_local_materialization"

    @model_validator(mode="after")
    def validate_receipt(self) -> GaussianInputMaterializationReceipt:
        if self.contract_version != GAUSSIAN_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION:
            raise ValueError("Gaussian materialization contract version mismatch")
        if not self.workdir.is_absolute():
            raise ValueError("Gaussian materialization workdir must be absolute")
        if self.final_input_approval_ref.ref_type != "final_input_approval":
            raise ValueError("final input approval ref type mismatch")
        if self.authorization_ref.ref_type != "compute_authorization":
            raise ValueError("authorization ref type mismatch")
        if len(self.files) != 1 or self.files[0].relative_path != _INPUT_NAME:
            raise ValueError("Gaussian materialization must contain exactly input.gjf")
        if self.files[0].absolute_path != self.workdir / _INPUT_NAME:
            raise ValueError("Gaussian materialized file path does not match workdir")
        if self.final_input_gate.status != GateStatus.PASS:
            raise ValueError("Gaussian materialization requires final-input approval")
        if self.authorization_gate.status != GateStatus.PASS:
            raise ValueError("Gaussian materialization requires authorization")
        if self.filesystem_gate.status != GateStatus.PASS:
            raise ValueError("Gaussian materialization requires filesystem gate")
        if not self.filesystem_materialized or not self.readback_verified:
            raise ValueError("Gaussian materialization must record local readback")
        if self.remote_mutation_permitted or self.runner_dispatch_permitted:
            raise ValueError("local Gaussian materialization cannot permit remote execution")
        if (
            self.scientific_success
            or self.claim_release_performed
            or self.capability_promotion_performed
        ):
            raise ValueError("Gaussian materialization cannot claim scientific outcomes")
        return self


def materialize_gaussian_final_input(
    request: GaussianInputMaterializationRequest,
    *,
    now: datetime | None = None,
) -> GaussianInputMaterializationReceipt:
    checked = GaussianInputMaterializationRequest.model_validate(request.model_dump(mode="python"))
    rendered = GaussianGjfRenderingReceipt.model_validate(
        checked.rendered_input.model_dump(mode="python")
    )
    final_input_gate = validate_gaussian_rendered_final_input_approval(
        checked.input_preview,
        rendered,
        checked.final_input_approval,
    )
    authorization_gate = _authorization_gate(checked.authorization, now=now)
    filesystem_gate = _filesystem_gate(checked.workdir, checked.authorized_workdir)
    blockers = [
        *final_input_gate.blockers,
        *authorization_gate.blockers,
        *filesystem_gate.blockers,
    ]
    if blockers:
        raise GaussianQualificationBoundaryError(
            "Gaussian final input materialization denied: " + ", ".join(dict.fromkeys(blockers))
        )
    target = checked.workdir.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    staging: Path | None = None
    try:
        staging = Path(
            tempfile.mkdtemp(prefix=".authorized-gaussian-input.", dir=str(target.parent))
        )
        destination = staging / _INPUT_NAME
        data = rendered.gjf_text.encode("utf-8")
        destination.write_bytes(data)
        with destination.open("r+b") as handle:
            os.fsync(handle.fileno())
        if target.exists() or target.is_symlink():
            raise GaussianQualificationBoundaryError("materialization_target_exists")
        os.replace(staging, target)
        staging = None
    except GaussianQualificationBoundaryError:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        raise
    except OSError as exc:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        raise GaussianQualificationBoundaryError(
            f"Gaussian materialization filesystem failure: {exc}"
        ) from exc

    if checked.final_input_approval is None:
        raise GaussianQualificationBoundaryError("final_input_approval_missing")
    path = target / _INPUT_NAME
    data = path.read_bytes()
    expected = rendered.gjf_text.encode("utf-8")
    if data != expected:
        raise GaussianQualificationBoundaryError("materialized_file_hash_mismatch:input.gjf")
    file_record = GaussianMaterializedInputFile(
        absolute_path=path,
        content_sha256=sha256(data).hexdigest(),
        byte_size=len(data),
    )
    return GaussianInputMaterializationReceipt(
        receipt_id=f"gaussian-final-input-materialization.{checked.materialization_id}",
        materialization_id=checked.materialization_id,
        rendered_input_ref=rendered.render_id,
        final_input_approval_ref=checked.final_input_approval.ref(),
        authorization_ref=checked.authorization.ref(),
        authorization_gate=authorization_gate,
        final_input_gate=final_input_gate,
        filesystem_gate=filesystem_gate,
        workdir=target,
        files=[file_record],
    )


def _authorization_gate(
    authorization: ComputeAuthorization,
    *,
    now: datetime | None,
) -> GateResult:
    blockers: list[str] = []
    if authorization.authorization_ticket_ref != authorization.authorization_id:
        blockers.append("authorization_ticket_projection_mismatch")
    if authorization.approval_decision_ref is None:
        blockers.append("missing_approval_decision_ref")
    if _MATERIALIZATION_ACTION not in authorization.allowed_actions:
        blockers.append("action_not_authorized")
    if _MATERIALIZATION_ACTION not in authorization.allowed_commands:
        blockers.append("command_not_authorized")
    if _GAUSSIAN_PLUGIN_ID not in authorization.allowed_plugins:
        blockers.append("plugin_not_authorized")
    if authorization.target_environment != "local":
        blockers.append("target_environment_not_authorized")
    if authorization.side_effect_level is None:
        blockers.append("missing_side_effect_level")
    if not authorization.stop_conditions:
        blockers.append("missing_stop_conditions")
    ticket = None
    if (
        not blockers
        and authorization.authorization_ticket_ref is not None
        and authorization.approval_decision_ref is not None
        and authorization.side_effect_level is not None
    ):
        try:
            ticket = AuthorizationTicketModel(
                authorization_ticket_id=authorization.authorization_ticket_ref,
                approval_decision_ref=authorization.approval_decision_ref,
                side_effect_level=SideEffectLevel(authorization.side_effect_level),
                allowed_actions=list(authorization.allowed_actions),
                runner_profile_refs=list(authorization.allowed_runner_profiles),
                allowed_commands=list(authorization.allowed_commands),
                resource_limits={"plugins": list(authorization.allowed_plugins)},
                target_environment="local",
                stop_conditions=list(authorization.stop_conditions),
                expires_at=authorization.expires_at,
            )
        except (TypeError, ValueError):
            blockers.append("invalid_authorization_ticket_projection")
    if ticket is not None:
        blockers.extend(
            "compute_authorization_expired" if item == "authorization_ticket_expired" else item
            for item in validate_authorization_ticket_for_side_effect(
                ticket,
                action=_MATERIALIZATION_ACTION,
                target_environment="local",
                operator=authorization.operator,
                purpose=authorization.purpose,
                command=_MATERIALIZATION_ACTION,
                requested_resources={},
                now=now,
            ).blockers
        )
    blockers = list(dict.fromkeys(blockers))
    return GateResult(
        gate_id="gaussian.input_materialization.authorization",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message="Gaussian local materialization authorization passed."
        if not blockers
        else "Gaussian local materialization authorization failed.",
        evidence_refs=[authorization.authorization_id],
        blockers=blockers,
    )


def _filesystem_gate(workdir: Path, authorized_workdir: Path) -> GateResult:
    blockers: list[str] = []
    target = workdir.resolve()
    root = authorized_workdir.resolve()
    if target == root or root not in target.parents:
        blockers.append("materialization_workdir_outside_authorized_root")
    if target.exists() or target.is_symlink():
        blockers.append("materialization_target_exists")
    if not root.exists() or not root.is_dir():
        blockers.append("authorized_workdir_missing")
    return GateResult(
        gate_id="gaussian.input_materialization.filesystem",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message="Gaussian materialization directory is isolated and unused."
        if not blockers
        else "Gaussian materialization directory is unsafe.",
        evidence_refs=[str(root), str(target)],
        blockers=blockers,
    )


__all__ = [
    "GAUSSIAN_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION",
    "GaussianInputMaterializationReceipt",
    "GaussianInputMaterializationRequest",
    "GaussianMaterializedInputFile",
    "materialize_gaussian_final_input",
]
