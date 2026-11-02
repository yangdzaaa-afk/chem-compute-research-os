"""Durable identity and ordering contracts for execution attempts."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.contracts import (
    CanonicalExecutionChain,
    CanonicalExecutionContext,
    DomainRef,
)

EXECUTION_ATTEMPT_CONTRACT_VERSION = "chem_compute_core.execution_attempt.v1"


class ExecutionActionKind(StrEnum):
    PREPARE = "prepare"
    SUBMIT = "submit"
    OBSERVE = "observe"
    COLLECT = "collect"
    PARSE = "parse"
    QUALIFY = "qualification"
    FAIL = "fail"
    CANCEL = "cancel"
    BLOCK = "block"


class ExecutionLifecycleStage(StrEnum):
    PREPARED = "prepared"
    SUBMITTED = "submitted"
    OBSERVED = "observed"
    COLLECTED = "collected"
    PARSED = "parsed"
    QUALIFIED = "qualified"
    FAILED = "failed"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"


_ACTION_STAGE = {
    ExecutionActionKind.PREPARE: ExecutionLifecycleStage.PREPARED,
    ExecutionActionKind.SUBMIT: ExecutionLifecycleStage.SUBMITTED,
    ExecutionActionKind.OBSERVE: ExecutionLifecycleStage.OBSERVED,
    ExecutionActionKind.COLLECT: ExecutionLifecycleStage.COLLECTED,
    ExecutionActionKind.PARSE: ExecutionLifecycleStage.PARSED,
    ExecutionActionKind.QUALIFY: ExecutionLifecycleStage.QUALIFIED,
    ExecutionActionKind.FAIL: ExecutionLifecycleStage.FAILED,
    ExecutionActionKind.CANCEL: ExecutionLifecycleStage.CANCELLED,
    ExecutionActionKind.BLOCK: ExecutionLifecycleStage.BLOCKED,
}

_ALLOWED_STAGE_TRANSITIONS: dict[
    ExecutionLifecycleStage | None, frozenset[ExecutionLifecycleStage]
] = {
    None: frozenset({ExecutionLifecycleStage.PREPARED}),
    ExecutionLifecycleStage.PREPARED: frozenset(
        {
            ExecutionLifecycleStage.SUBMITTED,
            ExecutionLifecycleStage.FAILED,
            ExecutionLifecycleStage.CANCELLED,
            ExecutionLifecycleStage.BLOCKED,
        }
    ),
    ExecutionLifecycleStage.SUBMITTED: frozenset(
        {
            ExecutionLifecycleStage.OBSERVED,
            ExecutionLifecycleStage.FAILED,
            ExecutionLifecycleStage.CANCELLED,
            ExecutionLifecycleStage.BLOCKED,
        }
    ),
    ExecutionLifecycleStage.OBSERVED: frozenset(
        {
            ExecutionLifecycleStage.OBSERVED,
            ExecutionLifecycleStage.COLLECTED,
            ExecutionLifecycleStage.FAILED,
            ExecutionLifecycleStage.CANCELLED,
            ExecutionLifecycleStage.BLOCKED,
        }
    ),
    ExecutionLifecycleStage.COLLECTED: frozenset(
        {
            ExecutionLifecycleStage.PARSED,
            ExecutionLifecycleStage.FAILED,
            ExecutionLifecycleStage.BLOCKED,
        }
    ),
    ExecutionLifecycleStage.PARSED: frozenset(
        {
            ExecutionLifecycleStage.QUALIFIED,
            ExecutionLifecycleStage.FAILED,
            ExecutionLifecycleStage.BLOCKED,
        }
    ),
    ExecutionLifecycleStage.QUALIFIED: frozenset(),
    ExecutionLifecycleStage.FAILED: frozenset(),
    ExecutionLifecycleStage.CANCELLED: frozenset(),
    ExecutionLifecycleStage.BLOCKED: frozenset(),
}


def lifecycle_transition_allowed(
    previous_stage: ExecutionLifecycleStage | None,
    next_stage: ExecutionLifecycleStage,
) -> bool:
    """Return whether one persisted execution stage may follow another."""

    return next_stage in _ALLOWED_STAGE_TRANSITIONS.get(previous_stage, frozenset())


class ExecutionAttemptRecord(BaseModel):
    """Current durable revision of one node execution attempt."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal[EXECUTION_ATTEMPT_CONTRACT_VERSION] = (
        EXECUTION_ATTEMPT_CONTRACT_VERSION
    )
    attempt_ref: DomainRef
    action_id: str = Field(min_length=1)
    action_kind: ExecutionActionKind
    action_name: str = Field(min_length=1)
    attempt_number: int = Field(ge=1)
    task_graph_ref: DomainRef
    task_node_ref: DomainRef
    task_ref: DomainRef
    decision_package_ref: DomainRef
    authority_snapshot_ref: str = Field(min_length=1)
    authority_snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    authorization_ref: DomainRef
    input_refs: tuple[DomainRef, ...] = Field(min_length=1)
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    previous_stage: ExecutionLifecycleStage | None = None
    stage: ExecutionLifecycleStage
    run_ref: DomainRef | None = None
    scheduler_job_ref: DomainRef | None = None
    artifact_refs: tuple[DomainRef, ...] = ()
    parser_receipt_ref: DomainRef | None = None
    qualification_result_ref: DomainRef | None = None
    failure_ref: DomainRef | None = None
    failure_reason: str | None = None
    canonical_execution_context: CanonicalExecutionContext | None = None
    canonical_execution_chain: CanonicalExecutionChain | None = None
    idempotency_key: str = Field(min_length=1)
    recorded_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def issue(cls, **values: Any) -> ExecutionAttemptRecord:
        values = dict(values)
        values.setdefault("recorded_at", datetime.now(UTC))
        draft = cls.model_construct(**values, payload_sha256="0" * 64)
        values["payload_sha256"] = _payload_sha256(
            draft.model_dump(mode="json", exclude={"payload_sha256"})
        )
        return cls(**values)

    @model_validator(mode="after")
    def validate_record(self) -> ExecutionAttemptRecord:
        if self.attempt_ref.ref_type != "execution_attempt":
            raise ValueError("attempt_ref must refer to an execution_attempt")
        if self.task_graph_ref.ref_type != "task_graph":
            raise ValueError("task_graph_ref must refer to a task graph")
        if self.task_node_ref.ref_type not in {"task_node", "node"}:
            raise ValueError("task_node_ref must refer to a TaskGraph node")
        if self.task_ref.ref_type not in {
            "calculation_task",
            "task",
            "domain_task_plan",
        } and not self.task_ref.ref_type.endswith("_task"):
            raise ValueError("task_ref must refer to a calculation task")
        if self.decision_package_ref.ref_type not in {
            "research_decision_package",
            "rdp",
        }:
            raise ValueError("decision_package_ref must refer to a ResearchDecisionPackage")
        if self.authorization_ref.ref_type not in {
            "authorization_ticket",
            "compute_authorization",
            "authorization_receipt",
            "project_lease",
        }:
            raise ValueError("authorization_ref must refer to authorization")
        if self.action_name != self.action_name.strip():
            raise ValueError("action_name must be normalized")
        if any(character in self.action_name for character in "\r\n\0"):
            raise ValueError("action_name contains control characters")
        if self.stage != _ACTION_STAGE[self.action_kind]:
            raise ValueError("action_kind does not match lifecycle stage")
        if self.stage not in _ALLOWED_STAGE_TRANSITIONS.get(self.previous_stage, frozenset()):
            raise ValueError("execution lifecycle stage transition is not allowed")
        if (
            self.stage
            in {
                ExecutionLifecycleStage.SUBMITTED,
                ExecutionLifecycleStage.OBSERVED,
                ExecutionLifecycleStage.COLLECTED,
                ExecutionLifecycleStage.PARSED,
                ExecutionLifecycleStage.QUALIFIED,
            }
            and self.run_ref is None
        ):
            raise ValueError("execution stage requires a run_ref")
        if self.run_ref is not None and self.run_ref.ref_type not in {"run", "run_handle"}:
            raise ValueError("run_ref must refer to a run")
        if self.scheduler_job_ref is not None and self.scheduler_job_ref.ref_type not in {
            "scheduler_job",
            "job",
        }:
            raise ValueError("scheduler_job_ref must refer to a scheduler job")
        if any(ref.ref_type != "artifact" for ref in self.artifact_refs):
            raise ValueError("artifact_refs must refer to artifacts")
        if (
            self.parser_receipt_ref is not None
            and self.parser_receipt_ref.ref_type != "parser_receipt"
        ):
            raise ValueError("parser_receipt_ref must refer to a parser receipt")
        if (
            self.qualification_result_ref is not None
            and self.qualification_result_ref.ref_type != "qualification_result"
        ):
            raise ValueError("qualification_result_ref must refer to a qualification result")
        if self.failure_ref is not None and self.failure_ref.ref_type != "failure_event":
            raise ValueError("failure_ref must refer to a failure event")
        if (
            self.stage
            in {
                ExecutionLifecycleStage.COLLECTED,
                ExecutionLifecycleStage.PARSED,
                ExecutionLifecycleStage.QUALIFIED,
            }
            and not self.artifact_refs
        ):
            raise ValueError("collection and later stages require artifact_refs")
        if (
            self.stage in {ExecutionLifecycleStage.PARSED, ExecutionLifecycleStage.QUALIFIED}
            and self.parser_receipt_ref is None
        ):
            raise ValueError("parse and qualification stages require parser_receipt_ref")
        if self.parser_receipt_ref is not None and self.stage not in {
            ExecutionLifecycleStage.PARSED,
            ExecutionLifecycleStage.QUALIFIED,
            ExecutionLifecycleStage.FAILED,
            ExecutionLifecycleStage.BLOCKED,
        }:
            raise ValueError("parser receipt cannot be bound before the parsed stage")
        if (
            self.parser_receipt_ref is not None
            and self.stage in {ExecutionLifecycleStage.FAILED, ExecutionLifecycleStage.BLOCKED}
            and self.previous_stage
            not in {ExecutionLifecycleStage.COLLECTED, ExecutionLifecycleStage.PARSED}
        ):
            raise ValueError("parser receipt cannot be bound before the parsed stage")
        if (
            self.stage == ExecutionLifecycleStage.QUALIFIED
            and self.qualification_result_ref is None
        ):
            raise ValueError("qualification stage requires qualification_result_ref")
        if (
            self.qualification_result_ref is not None
            and self.stage != ExecutionLifecycleStage.QUALIFIED
        ):
            raise ValueError("qualification result can only be bound at the qualified stage")
        if (
            self.stage
            in {
                ExecutionLifecycleStage.FAILED,
                ExecutionLifecycleStage.BLOCKED,
            }
            and self.failure_ref is None
            and not (self.failure_reason or "").strip()
        ):
            raise ValueError("failed or blocked stages require a failure reason or ref")
        self._validate_execution_identity()
        if self.payload_sha256 != _payload_sha256(
            self.model_dump(mode="json", exclude={"payload_sha256"})
        ):
            raise ValueError("execution attempt payload hash mismatch")
        return self

    def _validate_execution_identity(self) -> None:
        context = self.canonical_execution_context
        if context is not None:
            if context.task_graph_ref != self.task_graph_ref or context.task_ref != self.task_ref:
                raise ValueError("canonical execution context does not match execution attempt")
            if self.run_ref is not None and (
                context.run_ref is None or context.run_ref != self.run_ref
            ):
                raise ValueError("canonical execution context run does not match execution attempt")
        chain = self.canonical_execution_chain
        if chain is not None:
            if (
                chain.research_decision_package_ref != self.decision_package_ref
                or chain.task_graph_ref != self.task_graph_ref
                or chain.task_ref != self.task_ref
                or chain.run_ref != self.run_ref
            ):
                raise ValueError("canonical execution chain does not match execution attempt")
            if chain.parser_receipt_ref != self.parser_receipt_ref:
                raise ValueError("canonical execution chain parser ref does not match attempt")
            if chain.qualification_result_ref != self.qualification_result_ref:
                raise ValueError(
                    "canonical execution chain qualification ref does not match attempt"
                )


def _payload_sha256(values: dict[str, Any]) -> str:
    payload = dict(values)
    payload.pop("payload_sha256", None)
    return sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            default=_json_default,
        ).encode("utf-8")
    ).hexdigest()


def _json_default(value: object) -> object:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"unsupported execution payload value: {type(value).__name__}")


__all__ = [
    "EXECUTION_ATTEMPT_CONTRACT_VERSION",
    "ExecutionActionKind",
    "ExecutionAttemptRecord",
    "ExecutionLifecycleStage",
    "lifecycle_transition_allowed",
]
