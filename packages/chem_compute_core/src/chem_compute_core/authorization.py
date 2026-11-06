from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from chem_compute_core.contracts import (
    ComputeAuthorization,
    DomainRef,
    GateResult,
    GateStatus,
    Severity,
)

AUTHORIZATION_RECEIPT_SCHEMA_VERSION = "chem_compute_core.authorization_receipt.v1"
_AUTHORIZATION_RECEIPT_ID_PREFIX = "authorization.receipt.v1."


class SideEffectLevel(StrEnum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"
    P5 = "P5"
    P6 = "P6"


class ApprovalState(StrEnum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    GRANTED = "granted"
    DENIED = "denied"
    EXPIRED = "expired"
    REVOKED = "revoked"


class AuthorizationReceiptKind(StrEnum):
    APPROVAL = "approval"
    REFUSAL = "refusal"
    EXPIRED = "expired"
    WRONG_SCOPE = "wrong_scope"
    OVER_BUDGET = "over_budget"
    MANUAL_TAKEOVER = "manual_takeover"


class ApprovalRequestCreate(BaseModel):
    approval_request_id: str = Field(min_length=1)
    action_scope: list[str] = Field(min_length=1)
    side_effect_level: SideEffectLevel
    requested_by: str = Field(min_length=1)
    target_refs: list[str] = Field(default_factory=list)
    resource_envelope_ref: str | None = None
    justification: str = Field(min_length=1)
    risk_summary: str | None = None
    expires_at: datetime | None = None


class ApprovalRequestModel(ApprovalRequestCreate):
    pass


class ApprovalDecisionCreate(BaseModel):
    approval_decision_id: str = Field(min_length=1)
    approval_request_ref: str = Field(min_length=1)
    decision: ApprovalState
    granted_scope: list[str] = Field(default_factory=list)
    decided_by: str = Field(min_length=1)
    decision_reason: str = Field(min_length=1)
    expires_at: datetime | None = None
    supersedes_ref: str | None = None

    @field_validator("granted_scope")
    @classmethod
    def reject_unbounded_scope(cls, granted_scope: list[str]) -> list[str]:
        if any(scope.casefold() == "all" for scope in granted_scope):
            raise ValueError("granted_scope cannot contain all")
        return granted_scope


class ApprovalDecisionModel(ApprovalDecisionCreate):
    pass


class AuthorizationTicketIssueRequest(BaseModel):
    authorization_ticket_id: str = Field(min_length=1)
    approval_decision_ref: str = Field(min_length=1)
    side_effect_level: SideEffectLevel
    allowed_actions: list[str] = Field(min_length=1)
    runner_profile_refs: list[str] = Field(default_factory=list)
    allowed_commands: list[str] = Field(default_factory=list)
    resource_limits: dict[str, Any] = Field(default_factory=dict)
    target_environment: str = "local"
    stop_conditions: list[str] = Field(default_factory=list)
    expires_at: datetime

    @model_validator(mode="after")
    def validate_command_scope(self) -> AuthorizationTicketIssueRequest:
        if (
            self.side_effect_level
            in {
                SideEffectLevel.P4,
                SideEffectLevel.P5,
                SideEffectLevel.P6,
            }
            and not self.allowed_commands
        ):
            raise ValueError("allowed_commands are required for P4+ tickets")
        return self


class AuthorizationTicketModel(AuthorizationTicketIssueRequest):
    pass


class AuthorizationEvidenceReceiptModel(BaseModel):
    schema_version: str = Field(
        default=AUTHORIZATION_RECEIPT_SCHEMA_VERSION,
        pattern="^chem_compute_core\\.authorization_receipt\\.v1$",
    )
    receipt_id: str = Field(min_length=1)
    content_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    receipt_kind: AuthorizationReceiptKind
    authorization_ticket_ref: str | None = None
    approval_decision_ref: str | None = None
    side_effect_level: SideEffectLevel | None = None
    authorization_status: str = Field(pattern="^(approved|refused)$")
    action: str = Field(min_length=1)
    target_environment: str = Field(min_length=1)
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    runner_profile_ref: str | None = None
    command: str | None = None
    requested_resources: dict[str, float] = Field(default_factory=dict)
    gate_id: str = Field(min_length=1)
    gate_status: GateStatus
    denied_reason: str | None = None
    blockers: list[str] = Field(default_factory=list)
    authoritative_refs: list[str] = Field(min_length=1)
    evidence_refs: list[str] = Field(default_factory=list)
    created_at: datetime

    @model_validator(mode="after")
    def validate_content_address(self) -> AuthorizationEvidenceReceiptModel:
        expected_digest = _authorization_receipt_content_sha256(self)
        if self.content_sha256 != expected_digest:
            raise ValueError("authorization receipt content_sha256 does not match its content")
        if self.receipt_id != f"{_AUTHORIZATION_RECEIPT_ID_PREFIX}{expected_digest}":
            raise ValueError("authorization receipt_id does not match its content_sha256")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.receipt_id, ref_type="authorization_receipt")


class AuthorizationDecisionEvaluationModel(BaseModel):
    gate: GateResult
    receipt: AuthorizationEvidenceReceiptModel

    @model_validator(mode="after")
    def validate_gate_receipt_alignment(self) -> AuthorizationDecisionEvaluationModel:
        if self.receipt.gate_id != self.gate.gate_id:
            raise ValueError("authorization receipt gate_id must match the evaluated gate")
        if self.receipt.gate_status != self.gate.status:
            raise ValueError("authorization receipt gate_status must match the evaluated gate")
        if self.receipt.blockers != self.gate.blockers:
            raise ValueError("authorization receipt blockers must match the evaluated gate")
        return self


class AuthorizationReceiptJournal:
    """Process-local receipt lookup for runner results; it performs no durable writes."""

    def __init__(self) -> None:
        self._receipts: dict[str, AuthorizationEvidenceReceiptModel] = {}

    def record(self, receipt: AuthorizationEvidenceReceiptModel) -> DomainRef:
        existing = self._receipts.get(receipt.receipt_id)
        if existing is not None and existing.content_sha256 != receipt.content_sha256:
            raise ValueError("authorization receipt id collision")
        self._receipts[receipt.receipt_id] = receipt.model_copy(deep=True)
        return receipt.ref()

    def get(
        self,
        receipt_ref: DomainRef | str,
    ) -> AuthorizationEvidenceReceiptModel:
        if isinstance(receipt_ref, DomainRef):
            if receipt_ref.ref_type != "authorization_receipt":
                raise ValueError(
                    "authorization receipt lookup requires authorization_receipt ref_type"
                )
            receipt_id = receipt_ref.ref_id
        else:
            receipt_id = receipt_ref
        try:
            return self._receipts[receipt_id].model_copy(deep=True)
        except KeyError as exc:
            raise KeyError(f"unknown authorization receipt: {receipt_id}") from exc

    def refs(self) -> list[DomainRef]:
        return [self._receipts[receipt_id].ref() for receipt_id in sorted(self._receipts)]


_SIDE_EFFECT_LEVEL_ORDER = {
    SideEffectLevel.P0: 0,
    SideEffectLevel.P1: 1,
    SideEffectLevel.P2: 2,
    SideEffectLevel.P3: 3,
    SideEffectLevel.P4: 4,
    SideEffectLevel.P5: 5,
    SideEffectLevel.P6: 6,
}


def validate_side_effect_level(side_effect_level: SideEffectLevel) -> SideEffectLevel:
    return side_effect_level


def validate_authorization_ticket_for_side_effect(
    ticket: AuthorizationTicketModel | None,
    *,
    action: str,
    target_environment: str,
    operator: str,
    purpose: str,
    runner_profile_ref: str | None = None,
    command: str | None = None,
    requested_resources: Mapping[str, int | float] | None = None,
    now: datetime | None = None,
) -> GateResult:
    blockers: list[str] = []
    recommendations: list[str] = []

    if not operator.strip():
        blockers.append("missing_operator")
    if not purpose.strip():
        blockers.append("missing_purpose")
    if not action.strip():
        blockers.append("missing_action")
    if not target_environment.strip():
        blockers.append("missing_target_environment")

    if ticket is None:
        blockers.append("missing_authorization_ticket")
        recommendations.append("Issue an authorization ticket before requesting side effects.")
        return GateResult(
            gate_id="core.authorization.ticket_side_effect",
            status=GateStatus.FAIL,
            severity=Severity.HIGH,
            message="Authorization ticket validation failed.",
            evidence_refs=[],
            blockers=blockers,
            recommendations=recommendations,
        )

    evidence_refs = [ticket.authorization_ticket_id]
    effective_now = now or datetime.now(UTC)
    if effective_now.tzinfo is None:
        effective_now = effective_now.replace(tzinfo=UTC)
    expires_at = ticket.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    else:
        expires_at = expires_at.astimezone(UTC)

    if expires_at <= effective_now:
        blockers.append("authorization_ticket_expired")
        recommendations.append("Issue a fresh authorization ticket before requesting side effects.")
    if action and action not in ticket.allowed_actions:
        blockers.append("action_not_authorized")
        recommendations.append("Request only actions listed in the authorization ticket.")
    if target_environment and target_environment != ticket.target_environment:
        blockers.append("target_environment_not_authorized")
        recommendations.append(
            "Use the ticket target environment or request a narrowed replacement ticket."
        )
    if runner_profile_ref and runner_profile_ref not in ticket.runner_profile_refs:
        blockers.append("runner_profile_not_authorized")
        recommendations.append("Use an allowed runner profile or request a ticket for this runner.")

    level = _SIDE_EFFECT_LEVEL_ORDER[ticket.side_effect_level]
    if level >= _SIDE_EFFECT_LEVEL_ORDER[SideEffectLevel.P1] and not ticket.stop_conditions:
        blockers.append("missing_stop_conditions")
        recommendations.append("Record stop conditions before allowing side effects.")
    if level >= _SIDE_EFFECT_LEVEL_ORDER[SideEffectLevel.P4] and not command:
        blockers.append("missing_command")
        recommendations.append("Record the command/template being authorized for P4+ side effects.")
    if command and command not in ticket.allowed_commands:
        blockers.append("command_not_authorized")
        recommendations.append("Use only commands listed in the authorization ticket.")

    for resource_name, requested_value in (requested_resources or {}).items():
        limit_value = ticket.resource_limits.get(resource_name)
        if limit_value is None:
            blockers.append(f"missing_resource_limit:{resource_name}")
            recommendations.append(f"Add {resource_name} to the ticket resource limits.")
            continue
        try:
            requested_number = float(requested_value)
            limit_number = float(limit_value)
        except (TypeError, ValueError):
            blockers.append(f"invalid_resource_budget:{resource_name}")
            recommendations.append(f"Use numeric requested and limit values for {resource_name}.")
            continue
        if requested_number > limit_number:
            blockers.append(f"resource_budget_exceeded:{resource_name}")
            recommendations.append(
                f"Reduce requested {resource_name} or request a larger ticket budget."
            )

    return GateResult(
        gate_id="core.authorization.ticket_side_effect",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "Authorization ticket validation passed."
            if not blockers
            else "Authorization ticket validation failed."
        ),
        evidence_refs=evidence_refs,
        blockers=blockers,
        recommendations=recommendations,
    )


def build_authorization_evidence_receipt(
    ticket: AuthorizationTicketModel | None,
    *,
    action: str,
    target_environment: str,
    operator: str,
    purpose: str,
    authoritative_refs: list[str],
    runner_profile_ref: str | None = None,
    command: str | None = None,
    requested_resources: Mapping[str, int | float] | None = None,
    now: datetime | None = None,
) -> AuthorizationEvidenceReceiptModel:
    return evaluate_authorization_ticket_for_side_effect(
        ticket,
        action=action,
        target_environment=target_environment,
        operator=operator,
        purpose=purpose,
        authoritative_refs=authoritative_refs,
        runner_profile_ref=runner_profile_ref,
        command=command,
        requested_resources=requested_resources,
        now=now,
    ).receipt


def evaluate_authorization_ticket_for_side_effect(
    ticket: AuthorizationTicketModel | None,
    *,
    action: str,
    target_environment: str,
    operator: str,
    purpose: str,
    authoritative_refs: list[str],
    runner_profile_ref: str | None = None,
    command: str | None = None,
    requested_resources: Mapping[str, int | float] | None = None,
    now: datetime | None = None,
) -> AuthorizationDecisionEvaluationModel:
    created_at = _normalized_utc_timestamp(now)
    gate = validate_authorization_ticket_for_side_effect(
        ticket,
        action=action,
        target_environment=target_environment,
        operator=operator,
        purpose=purpose,
        runner_profile_ref=runner_profile_ref,
        command=command,
        requested_resources=requested_resources,
        now=created_at,
    )
    receipt = _build_authorization_evidence_receipt_from_gate(
        authorization_ticket_ref=(ticket.authorization_ticket_id if ticket is not None else None),
        approval_decision_ref=ticket.approval_decision_ref if ticket is not None else None,
        side_effect_level=ticket.side_effect_level if ticket is not None else None,
        action=action,
        target_environment=target_environment,
        operator=operator,
        purpose=purpose,
        authoritative_refs=authoritative_refs,
        runner_profile_ref=runner_profile_ref,
        command=command,
        requested_resources=requested_resources,
        gate=gate,
        created_at=created_at,
    )
    return AuthorizationDecisionEvaluationModel(gate=gate, receipt=receipt)


def build_compute_authorization_evidence_receipt(
    authorization: ComputeAuthorization,
    *,
    gate: GateResult,
    action: str,
    target_environment: str,
    authoritative_refs: list[str],
    runner_profile_ref: str | None = None,
    command: str | None = None,
    requested_resources: Mapping[str, int | float] | None = None,
    now: datetime | None = None,
) -> AuthorizationEvidenceReceiptModel:
    side_effect_level_value = getattr(authorization, "side_effect_level", None)
    side_effect_level = (
        SideEffectLevel(side_effect_level_value) if side_effect_level_value is not None else None
    )
    return _build_authorization_evidence_receipt_from_gate(
        authorization_ticket_ref=authorization.authorization_ticket_ref,
        approval_decision_ref=getattr(authorization, "approval_decision_ref", None),
        side_effect_level=side_effect_level,
        action=action,
        target_environment=target_environment,
        operator=authorization.operator,
        purpose=authorization.purpose,
        authoritative_refs=authoritative_refs,
        runner_profile_ref=runner_profile_ref,
        command=command,
        requested_resources=requested_resources,
        gate=gate,
        created_at=_normalized_utc_timestamp(now),
    )


def _build_authorization_evidence_receipt_from_gate(
    *,
    authorization_ticket_ref: str | None,
    approval_decision_ref: str | None,
    side_effect_level: SideEffectLevel | None,
    action: str,
    target_environment: str,
    operator: str,
    purpose: str,
    authoritative_refs: list[str],
    runner_profile_ref: str | None,
    command: str | None,
    requested_resources: Mapping[str, int | float] | None,
    gate: GateResult,
    created_at: datetime,
) -> AuthorizationEvidenceReceiptModel:
    authorization_status = "approved" if gate.status == GateStatus.PASS else "refused"
    payload: dict[str, Any] = {
        "schema_version": AUTHORIZATION_RECEIPT_SCHEMA_VERSION,
        "receipt_kind": _authorization_receipt_kind(action=action, gate=gate),
        "authorization_ticket_ref": authorization_ticket_ref,
        "approval_decision_ref": approval_decision_ref,
        "side_effect_level": side_effect_level,
        "authorization_status": authorization_status,
        "action": action,
        "target_environment": target_environment,
        "operator": operator,
        "purpose": purpose,
        "runner_profile_ref": runner_profile_ref,
        "command": command,
        "requested_resources": {
            str(name): float(value) for name, value in (requested_resources or {}).items()
        },
        "gate_id": gate.gate_id,
        "gate_status": gate.status,
        "denied_reason": gate.blockers[0] if gate.blockers else None,
        "blockers": list(gate.blockers),
        "authoritative_refs": list(dict.fromkeys(authoritative_refs)),
        "evidence_refs": list(dict.fromkeys(gate.evidence_refs)),
        "created_at": created_at,
    }
    unaddressed_receipt = AuthorizationEvidenceReceiptModel.model_construct(
        receipt_id="pending",
        content_sha256="0" * 64,
        **payload,
    )
    digest = _authorization_receipt_content_sha256(unaddressed_receipt)
    return AuthorizationEvidenceReceiptModel(
        receipt_id=f"{_AUTHORIZATION_RECEIPT_ID_PREFIX}{digest}",
        content_sha256=digest,
        **payload,
    )


def _authorization_receipt_kind(
    *,
    action: str,
    gate: GateResult,
) -> AuthorizationReceiptKind:
    normalized_action = action.casefold().replace("-", "_").replace(".", "_")
    blocker_set = set(gate.blockers)
    if "manual_takeover" in normalized_action or "human_takeover" in normalized_action:
        return AuthorizationReceiptKind.MANUAL_TAKEOVER
    if gate.status == GateStatus.PASS:
        return AuthorizationReceiptKind.APPROVAL
    if (
        "authorization_ticket_expired" in blocker_set
        or "compute_authorization_expired" in blocker_set
    ):
        return AuthorizationReceiptKind.EXPIRED
    if any(blocker.startswith("resource_budget_exceeded:") for blocker in blocker_set):
        return AuthorizationReceiptKind.OVER_BUDGET
    wrong_scope_blockers = {
        "action_not_authorized",
        "target_environment_not_authorized",
        "runner_profile_not_authorized",
        "requested_runner_profile_mismatch",
        "plugin_not_authorized",
        "command_not_authorized",
    }
    if blocker_set & wrong_scope_blockers:
        return AuthorizationReceiptKind.WRONG_SCOPE
    return AuthorizationReceiptKind.REFUSAL


def _normalized_utc_timestamp(value: datetime | None) -> datetime:
    timestamp = value or datetime.now(UTC)
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


def _authorization_receipt_content_sha256(
    value: AuthorizationEvidenceReceiptModel,
) -> str:
    payload = value.model_dump(
        mode="json",
        exclude={"receipt_id", "content_sha256"},
    )
    encoded = json.dumps(
        payload,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def build_approval_request(request: ApprovalRequestCreate) -> ApprovalRequestModel:
    return ApprovalRequestModel(**request.model_dump())


def record_approval_decision(request: ApprovalDecisionCreate) -> ApprovalDecisionModel:
    return ApprovalDecisionModel(**request.model_dump())


def issue_authorization_ticket_from_decision(
    request: AuthorizationTicketIssueRequest,
) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(**request.model_dump())


def build_compute_authorization_from_ticket(
    ticket: AuthorizationTicketModel,
    *,
    operator: str,
    purpose: str,
) -> ComputeAuthorization:
    limits = ticket.resource_limits
    return ComputeAuthorization(
        authorization_id=ticket.authorization_ticket_id,
        operator=operator,
        purpose=purpose,
        allowed_plugins=list(limits.get("plugins", [])),
        allowed_runner_profiles=list(ticket.runner_profile_refs),
        max_walltime_minutes=int(limits.get("max_walltime_minutes", 0)),
        expires_at=ticket.expires_at,
        allowed_commands=list(ticket.allowed_commands),
        max_nodes=int(limits.get("max_nodes", 0)),
        max_cpus=int(limits.get("max_cpus", 0)),
        max_gpus=int(limits.get("max_gpus", 0)),
        max_storage_gb=float(limits.get("max_storage_gb", 0.0)),
        stop_conditions=list(ticket.stop_conditions),
        authorization_ticket_ref=ticket.authorization_ticket_id,
        approval_decision_ref=ticket.approval_decision_ref,
        side_effect_level=ticket.side_effect_level.value,
        allowed_actions=list(ticket.allowed_actions),
        target_environment=ticket.target_environment,
    )
