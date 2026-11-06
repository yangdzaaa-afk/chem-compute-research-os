"""Publish one approved ML input file locally; never dispatch training or evaluation."""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

from chem_compute_core.authorization import (
    AuthorizationDecisionEvaluationModel,
    AuthorizationEvidenceReceiptModel,
    AuthorizationTicketModel,
    SideEffectLevel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import DomainRef, GateResult, GateStatus, Severity
from chem_compute_core.file_output import PinnedOutputDirectory, publish_new_bytes
from chem_compute_core.final_input_approval import FinalInputApprovalDecision
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ml.final_input_approval import validate_ml_final_input_approval
from chem_compute_ml.input_objects import MlInputObjectPreview, compiled_ml_input_bytes
from chem_compute_ml.task_families import MlQualificationBoundaryError

_FILENAME: Literal["ml-input-preview.json"] = "ml-input-preview.json"
_ACTION = "ml.input.materialize"
_GATE_PREFIX = "ml.input_materialization."


class MlInputByteMaterializationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    materialization_id: str = Field(min_length=1)
    input_preview: MlInputObjectPreview
    final_input_approval_decision: FinalInputApprovalDecision | None = None
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    runner_profile_ref: str = Field(min_length=1)
    workdir: Path
    authorized_workdir: Path

    @model_validator(mode="after")
    def require_identifiers(self) -> MlInputByteMaterializationRequest:
        for field in ("materialization_id", "operator", "purpose", "runner_profile_ref"):
            if not getattr(self, field).strip():
                raise ValueError(f"{field} must not be blank")
        return self


class MlInputByteMaterializationAdmission(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    materialization_permitted: bool
    gates: tuple[GateResult, ...]
    blockers: tuple[str, ...]

    @model_validator(mode="after")
    def validate_gates(self) -> MlInputByteMaterializationAdmission:
        _require_gate_order(self.gates, ("final_input_approval", "authorization", "filesystem"))
        if self.materialization_permitted != all(g.status == GateStatus.PASS for g in self.gates):
            raise ValueError("materialization permission must match all gates")
        if self.blockers != tuple(dict.fromkeys(b for g in self.gates for b in g.blockers)):
            raise ValueError("materialization blockers must match gate blockers")
        return self


class MlInputByteMaterializationReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    receipt_id: str
    materialization_id: str
    input_preview_ref: str
    relative_path: Literal["ml-input-preview.json"] = _FILENAME
    workdir: Path
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    byte_size: int = Field(gt=0)
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    final_input_approval_ref: DomainRef
    authorization_receipt: AuthorizationEvidenceReceiptModel
    gates: tuple[GateResult, ...]
    authorized_at: datetime
    qualification_ceiling: Literal["authorized_local_materialization"] = (
        "authorized_local_materialization"
    )
    training_or_evaluation_executed: Literal[False] = False
    registry_promotion_permitted: Literal[False] = False
    runner_dispatch_permitted: Literal[False] = False

    @model_validator(mode="after")
    def validate_receipt(self) -> MlInputByteMaterializationReceipt:
        _require_gate_order(
            self.gates, ("final_input_approval", "authorization", "filesystem", "readback")
        )
        if any(g.status != GateStatus.PASS or g.blockers for g in self.gates):
            raise ValueError("ML materialization receipt requires passing gates")
        auth = self.authorization_receipt
        if (
            not self.workdir.is_absolute()
            or self.final_input_approval_ref.ref_type != "final_input_approval"
            or auth.authorization_status != "approved"
            or auth.gate_status != GateStatus.PASS
            or auth.blockers
            or auth.side_effect_level in {None, SideEffectLevel.P0}
            or not auth.authorization_ticket_ref
            or not auth.approval_decision_ref
            or not auth.runner_profile_ref
            or auth.action != _ACTION
            or auth.command != _ACTION
            or auth.target_environment != "local"
            or auth.requested_resources != {"storage_bytes": self.byte_size}
            or auth.created_at != self.authorized_at
            or auth.authoritative_refs
            != list(
                dict.fromkeys(
                    [
                        self.materialization_id,
                        self.input_preview_ref,
                        self.final_input_approval_ref.ref_id,
                    ]
                )
            )
        ):
            raise ValueError("ML materialization receipt authorization binding mismatch")
        return self


def build_ml_input_byte_materialization_admission(
    request: MlInputByteMaterializationRequest, *, now: datetime | None = None
) -> MlInputByteMaterializationAdmission:
    """Read-only preflight; permission never substitutes for checks at publication."""
    checked = MlInputByteMaterializationRequest.model_validate(request.model_dump(mode="python"))
    final_gate = _final_input_gate(checked)
    byte_size = 0
    if final_gate.status == GateStatus.PASS:
        byte_size = len(compiled_ml_input_bytes(checked.input_preview))
    budget_blockers = _storage_budget_blockers(checked.authorization_ticket)
    authorization_gate = (
        _gate("authorization", budget_blockers, "Invalid ML input storage byte budget.")
        if budget_blockers
        else _authorization_gate(
            _authorization(checked, byte_size=byte_size, now=now), checked.authorization_ticket
        )
    )
    gates = (
        final_gate,
        authorization_gate,
        _filesystem_gate(checked),
    )
    return MlInputByteMaterializationAdmission(
        materialization_permitted=all(g.status == GateStatus.PASS for g in gates),
        gates=gates,
        blockers=tuple(dict.fromkeys(b for g in gates for b in g.blockers)),
    )


def materialize_ml_input_bytes(
    request: MlInputByteMaterializationRequest,
    *,
    clock: Callable[[], datetime] | None = None,
) -> MlInputByteMaterializationReceipt:
    """Exclusively publish and verify approved bytes in an existing pinned directory.

    The optional Python clock is for deterministic validation. Runtime calls read
    the local UTC clock afresh before staging and before publication. A failed
    post-publication readback may leave the final file: never delete or retry it.
    """
    checked = MlInputByteMaterializationRequest.model_validate(request.model_dump(mode="python"))
    current_time = clock or (lambda: datetime.now(UTC))
    last_time: datetime | None = None

    def sample_time() -> datetime:
        nonlocal last_time
        value = current_time()
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise MlQualificationBoundaryError("materialization_clock_requires_aware_datetime")
        value = value.astimezone(UTC)
        if last_time is not None and value < last_time:
            raise MlQualificationBoundaryError("materialization_clock_moved_backwards")
        last_time = value
        return value

    admission = build_ml_input_byte_materialization_admission(checked, now=sample_time())
    if not admission.materialization_permitted:
        raise MlQualificationBoundaryError(
            "ML input byte materialization denied: " + ", ".join(admission.blockers)
        )
    content = compiled_ml_input_bytes(checked.input_preview)
    manifest = checked.input_preview.decision_bound_input_manifest
    approval = checked.final_input_approval_decision
    # Admission already requires both; keep the narrowing explicit.
    if manifest is None or approval is None:
        raise MlQualificationBoundaryError("ml_input_materialization_binding_required")
    binding = manifest.files[0]
    digest = sha256(content).hexdigest()
    if (
        len(manifest.files) != 1
        or binding.relative_path != _FILENAME
        or binding.byte_length != len(content)
        or binding.content_sha256 != digest
    ):
        raise MlQualificationBoundaryError("ml_compiled_input_byte_binding_mismatch")

    publication_authorization: AuthorizationDecisionEvaluationModel | None = None
    staged_identity: tuple[int, ...] | None = None

    def authorize_now() -> AuthorizationDecisionEvaluationModel:
        evaluation = _authorization(checked, byte_size=len(content), now=sample_time())
        gate = _authorization_gate(evaluation, checked.authorization_ticket)
        if gate.status != GateStatus.PASS:
            raise MlQualificationBoundaryError(
                "ML input materialization authorization denied: " + ", ".join(gate.blockers)
            )
        return evaluation

    try:
        with PinnedOutputDirectory(checked.workdir) as directory:
            directory.verify()
            authorize_now()

            def before_publish(_name: str, identity: tuple[int, ...]) -> None:
                nonlocal publication_authorization, staged_identity
                directory.verify()
                publication_authorization = authorize_now()
                staged_identity = identity

            written = publish_new_bytes(
                Path(_FILENAME), content, parent_fd=directory.fd, on_staged=before_publish
            )
            readback, identity = directory.read_bytes(_FILENAME, max_bytes=len(content))
            directory.verify()
    except FileExistsError as exc:
        raise MlQualificationBoundaryError("materialization_target_exists") from exc
    except MlQualificationBoundaryError:
        raise
    except (OSError, ValueError, NotImplementedError) as exc:
        raise MlQualificationBoundaryError(
            f"ML input materialization filesystem failure: {exc}"
        ) from exc

    if (
        written != len(content)
        or len(readback) != len(content)
        or readback != content
        or sha256(readback).hexdigest() != digest
        or staged_identity is None
        or identity[:2] != staged_identity[:2]
        or publication_authorization is None
    ):
        raise MlQualificationBoundaryError("ml_input_materialization_readback_mismatch")
    return MlInputByteMaterializationReceipt(
        receipt_id=f"ml-input-byte-materialization.{checked.materialization_id}",
        materialization_id=checked.materialization_id,
        input_preview_ref=checked.input_preview.preview_id,
        workdir=checked.workdir,
        content_sha256=digest,
        byte_size=len(readback),
        manifest_sha256=manifest.manifest_sha256,
        final_input_approval_ref=approval.ref(),
        authorization_receipt=publication_authorization.receipt,
        authorized_at=publication_authorization.receipt.created_at,
        gates=(
            admission.gates[0],
            _authorization_gate(publication_authorization, checked.authorization_ticket),
            admission.gates[2],
            _gate(
                "readback",
                [],
                "The exact approved ML input bytes and file identity were read back.",
            ),
        ),
    )


def _final_input_gate(request: MlInputByteMaterializationRequest) -> GateResult:
    gate = validate_ml_final_input_approval(
        request.input_preview, request.final_input_approval_decision
    )
    blockers = list(gate.blockers)
    if request.input_preview.blockers or not request.input_preview.input_object_ready:
        blockers.append("ml_input_candidate_not_ready")
    if gate.status != GateStatus.PASS and not blockers:
        blockers.append("ml_final_input_approval_required")
    return _gate("final_input_approval", blockers, gate.message, gate.evidence_refs)


def _authorization(
    request: MlInputByteMaterializationRequest, *, byte_size: int, now: datetime | None
) -> AuthorizationDecisionEvaluationModel:
    # Consume the supplied core ticket directly, without reconstructing its scope.
    return evaluate_authorization_ticket_for_side_effect(
        request.authorization_ticket,
        action=_ACTION,
        target_environment="local",
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=[
            request.materialization_id,
            request.input_preview.preview_id,
            request.final_input_approval_decision.approval_id
            if request.final_input_approval_decision is not None
            else "missing_final_input_approval",
        ],
        runner_profile_ref=request.runner_profile_ref,
        command=_ACTION,
        requested_resources={"storage_bytes": byte_size},
        now=now,
    )


def _authorization_gate(
    evaluation: AuthorizationDecisionEvaluationModel, ticket: AuthorizationTicketModel | None
) -> GateResult:
    blockers = list(evaluation.gate.blockers)
    receipt = evaluation.receipt
    if receipt.side_effect_level == SideEffectLevel.P0:
        blockers.append("authorization_side_effect_level_insufficient")
    blockers.extend(_storage_budget_blockers(ticket))
    return _gate("authorization", blockers, evaluation.gate.message, evaluation.gate.evidence_refs)


def _storage_budget_blockers(ticket: AuthorizationTicketModel | None) -> list[str]:
    if ticket is None:
        return []  # The core evaluator reports the missing ticket.
    budget = ticket.resource_limits.get("storage_bytes")
    # The shared validator compares resource values; guard NaN/inf at this boundary too.
    try:
        valid_budget = budget is not None and math.isfinite(float(budget)) and float(budget) >= 0
    except (TypeError, ValueError, OverflowError):
        valid_budget = False
    return [] if valid_budget else ["invalid_resource_budget:storage_bytes"]


def _filesystem_gate(request: MlInputByteMaterializationRequest) -> GateResult:
    blockers: list[str] = []
    if any(
        not p.is_absolute() or ".." in p.parts
        for p in (request.workdir, request.authorized_workdir)
    ):
        blockers.append("workdir_must_be_absolute_without_traversal")
    elif request.workdir != request.authorized_workdir:
        blockers.append("workdir_outside_authorized_scope")
    else:
        try:
            with PinnedOutputDirectory(request.workdir) as directory:
                try:
                    os.stat(_FILENAME, dir_fd=directory.fd, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    blockers.append("materialization_target_exists")
                directory.verify()
        except (OSError, ValueError, NotImplementedError):
            blockers.append("pinned_output_directory_unavailable")
    return _gate(
        "filesystem", blockers, "ML input destination must be existing, pinned and exclusive."
    )


def _gate(
    name: str, blockers: list[str], message: str, evidence_refs: list[str] | None = None
) -> GateResult:
    blockers = list(dict.fromkeys(blockers))
    return GateResult(
        gate_id=_GATE_PREFIX + name,
        status=GateStatus.FAIL if blockers else GateStatus.PASS,
        severity=Severity.HIGH if blockers else Severity.INFO,
        message=message,
        evidence_refs=evidence_refs or [],
        blockers=blockers,
        recommendations=[],
    )


def _require_gate_order(gates: tuple[GateResult, ...], names: tuple[str, ...]) -> None:
    if tuple(g.gate_id for g in gates) != tuple(_GATE_PREFIX + name for name in names):
        raise ValueError("ML materialization requires the ordered boundary gates")
