from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from chem_compute_core.contracts import ComputeAuthorization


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


def validate_side_effect_level(side_effect_level: SideEffectLevel) -> SideEffectLevel:
    return side_effect_level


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
    )
