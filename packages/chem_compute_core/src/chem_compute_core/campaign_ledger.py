"""Immutable, operational-only campaign ledger contract.

This module intentionally records lifecycle facts without granting submission,
scientific, claim-release, publication, or promotion authority.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CAMPAIGN_LEDGER_CONTRACT_VERSION = "chem_compute_core.campaign_ledger.v1"
_SHA256_PATTERN = "^[0-9a-f]{64}$"


class CampaignLedgerState(StrEnum):
    REGISTERED = "registered"
    AUTHORIZED = "authorized"
    SUBMITTED = "submitted"
    RUNNING = "running"
    SCHEDULER_COMPLETED = "scheduler_completed"
    COLLECTED = "collected"
    PARSED = "parsed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CampaignLedgerAction(StrEnum):
    REGISTER = "register"
    AUTHORIZE = "authorize"
    SUBMIT = "submit"
    START = "start"
    COMPLETE_SCHEDULER = "complete_scheduler"
    COLLECT = "collect"
    PARSE = "parse"
    FAIL = "fail"
    CANCEL = "cancel"


_TRANSITIONS: dict[CampaignLedgerState | None, dict[CampaignLedgerAction, CampaignLedgerState]] = {
    None: {CampaignLedgerAction.REGISTER: CampaignLedgerState.REGISTERED},
    CampaignLedgerState.REGISTERED: {
        CampaignLedgerAction.AUTHORIZE: CampaignLedgerState.AUTHORIZED,
        CampaignLedgerAction.FAIL: CampaignLedgerState.FAILED,
        CampaignLedgerAction.CANCEL: CampaignLedgerState.CANCELLED,
    },
    CampaignLedgerState.AUTHORIZED: {
        CampaignLedgerAction.SUBMIT: CampaignLedgerState.SUBMITTED,
        CampaignLedgerAction.FAIL: CampaignLedgerState.FAILED,
        CampaignLedgerAction.CANCEL: CampaignLedgerState.CANCELLED,
    },
    CampaignLedgerState.SUBMITTED: {
        CampaignLedgerAction.START: CampaignLedgerState.RUNNING,
        CampaignLedgerAction.COMPLETE_SCHEDULER: CampaignLedgerState.SCHEDULER_COMPLETED,
        CampaignLedgerAction.FAIL: CampaignLedgerState.FAILED,
        CampaignLedgerAction.CANCEL: CampaignLedgerState.CANCELLED,
    },
    CampaignLedgerState.RUNNING: {
        CampaignLedgerAction.COMPLETE_SCHEDULER: CampaignLedgerState.SCHEDULER_COMPLETED,
        CampaignLedgerAction.FAIL: CampaignLedgerState.FAILED,
        CampaignLedgerAction.CANCEL: CampaignLedgerState.CANCELLED,
    },
    CampaignLedgerState.SCHEDULER_COMPLETED: {
        CampaignLedgerAction.COLLECT: CampaignLedgerState.COLLECTED,
        CampaignLedgerAction.FAIL: CampaignLedgerState.FAILED,
        CampaignLedgerAction.CANCEL: CampaignLedgerState.CANCELLED,
    },
    CampaignLedgerState.COLLECTED: {
        CampaignLedgerAction.PARSE: CampaignLedgerState.PARSED,
        CampaignLedgerAction.FAIL: CampaignLedgerState.FAILED,
        CampaignLedgerAction.CANCEL: CampaignLedgerState.CANCELLED,
    },
    CampaignLedgerState.PARSED: {},
    CampaignLedgerState.FAILED: {},
    CampaignLedgerState.CANCELLED: {},
}


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CampaignLedgerReference(_FrozenModel):
    ref_id: str = Field(min_length=1)
    sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("sha256")
    @classmethod
    def normalize_sha256(cls, value: str) -> str:
        return value.lower()


class CampaignLedgerParentLineage(_FrozenModel):
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    event_sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("event_sha256")
    @classmethod
    def normalize_event_sha256(cls, value: str) -> str:
        return value.lower()


class CampaignLedgerReferences(_FrozenModel):
    lineage_refs: tuple[CampaignLedgerReference, ...] = ()
    scheduler_job_refs: tuple[CampaignLedgerReference, ...] = ()
    runner_receipt_refs: tuple[CampaignLedgerReference, ...] = ()
    submission_receipt_refs: tuple[CampaignLedgerReference, ...] = ()
    input_refs: tuple[CampaignLedgerReference, ...] = ()
    output_refs: tuple[CampaignLedgerReference, ...] = ()
    authorization_refs: tuple[CampaignLedgerReference, ...] = ()
    evidence_refs: tuple[CampaignLedgerReference, ...] = ()

    @model_validator(mode="after")
    def validate_unique_refs(self) -> Self:
        ref_hashes: dict[str, str] = {}
        for refs in self._all_ref_groups().values():
            _validate_ref_group(refs)
            for ref in refs:
                previous_hash = ref_hashes.get(ref.ref_id)
                if previous_hash is not None and previous_hash != ref.sha256:
                    raise ValueError(f"reference {ref.ref_id} cannot be rebound across groups")
                ref_hashes[ref.ref_id] = ref.sha256
        return self

    def _all_ref_groups(self) -> dict[str, tuple[CampaignLedgerReference, ...]]:
        return {
            "lineage_refs": self.lineage_refs,
            "scheduler_job_refs": self.scheduler_job_refs,
            "runner_receipt_refs": self.runner_receipt_refs,
            "submission_receipt_refs": self.submission_receipt_refs,
            "input_refs": self.input_refs,
            "output_refs": self.output_refs,
            "authorization_refs": self.authorization_refs,
            "evidence_refs": self.evidence_refs,
        }


class CampaignLedgerTransitionRequest(_FrozenModel):
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    expected_version: int = Field(ge=0)
    action: CampaignLedgerAction
    actor: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    occurred_at: datetime
    idempotency_key: str = Field(min_length=1)
    refs: CampaignLedgerReferences = Field(default_factory=CampaignLedgerReferences)
    parent_lineage: CampaignLedgerParentLineage | None = None

    @field_validator("occurred_at")
    @classmethod
    def normalize_occurred_at(cls, value: datetime) -> datetime:
        return _normalize_occurred_at(value)


class CampaignLedgerEvent(_FrozenModel):
    contract_version: Literal["chem_compute_core.campaign_ledger.v1"] = (
        "chem_compute_core.campaign_ledger.v1"
    )
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    aggregate_version: int = Field(ge=1)
    previous_state: CampaignLedgerState | None
    current_state: CampaignLedgerState
    action: CampaignLedgerAction
    actor: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    occurred_at: datetime
    idempotency_key: str = Field(min_length=1)
    request_sha256: str = Field(pattern=_SHA256_PATTERN)
    previous_event_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    event_sha256: str = Field(pattern=_SHA256_PATTERN)
    parent_lineage: CampaignLedgerParentLineage | None = None
    refs: CampaignLedgerReferences
    allowed_actions: tuple[CampaignLedgerAction, ...]

    @field_validator("request_sha256", "previous_event_sha256", "event_sha256")
    @classmethod
    def normalize_hashes(cls, value: str | None) -> str | None:
        return value.lower() if value is not None else None

    @field_validator("occurred_at")
    @classmethod
    def normalize_occurred_at(cls, value: datetime) -> datetime:
        return _normalize_occurred_at(value)


class CampaignLedgerProjection(_FrozenModel):
    contract_version: Literal["chem_compute_core.campaign_ledger.v1"] = (
        "chem_compute_core.campaign_ledger.v1"
    )
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    aggregate_version: int = Field(ge=1)
    state: CampaignLedgerState
    allowed_actions: tuple[CampaignLedgerAction, ...]
    last_event_sha256: str = Field(pattern=_SHA256_PATTERN)
    parent_lineage: CampaignLedgerParentLineage | None = None
    refs: CampaignLedgerReferences

    @field_validator("last_event_sha256")
    @classmethod
    def normalize_last_event_sha256(cls, value: str) -> str:
        return value.lower()


class CampaignLedgerTransitionResult(_FrozenModel):
    event: CampaignLedgerEvent
    projection: CampaignLedgerProjection

    @field_validator("event")
    @classmethod
    def revalidate_event(cls, value: CampaignLedgerEvent) -> CampaignLedgerEvent:
        return CampaignLedgerEvent.model_validate(value.model_dump(mode="python"))

    @field_validator("projection")
    @classmethod
    def revalidate_projection(cls, value: CampaignLedgerProjection) -> CampaignLedgerProjection:
        return CampaignLedgerProjection.model_validate(value.model_dump(mode="python"))

    @model_validator(mode="after")
    def validate_event_projection_integrity(self) -> Self:
        _validate_standalone_event(self.event)
        if self.event.event_sha256 != campaign_ledger_event_sha256(self.event):
            raise ValueError("transition result event hash does not match canonical event")
        if self.projection != _projection_from_event(self.event):
            raise ValueError("transition result projection does not match event")
        return self


def canonical_campaign_ledger_request_bytes(request: CampaignLedgerTransitionRequest) -> bytes:
    request = CampaignLedgerTransitionRequest.model_validate(request.model_dump(mode="python"))
    return _canonical_json_bytes(
        {"contract_version": CAMPAIGN_LEDGER_CONTRACT_VERSION, **request.model_dump(mode="json")}
    )


def campaign_ledger_request_sha256(request: CampaignLedgerTransitionRequest) -> str:
    return sha256(canonical_campaign_ledger_request_bytes(request)).hexdigest()


def canonical_campaign_ledger_event_bytes(event: CampaignLedgerEvent) -> bytes:
    event = CampaignLedgerEvent.model_validate(event.model_dump(mode="python"))
    payload = event.model_dump(mode="json", exclude={"event_sha256"})
    return _canonical_json_bytes(payload)


def campaign_ledger_event_sha256(event: CampaignLedgerEvent) -> str:
    return sha256(canonical_campaign_ledger_event_bytes(event)).hexdigest()


def allowed_campaign_ledger_actions(
    state: CampaignLedgerState | None,
) -> tuple[CampaignLedgerAction, ...]:
    return tuple(_TRANSITIONS[state])


def apply_campaign_ledger_transition(
    projection: CampaignLedgerProjection | None,
    request: CampaignLedgerTransitionRequest,
    *,
    prior_event: CampaignLedgerEvent | None = None,
) -> CampaignLedgerTransitionResult:
    request = CampaignLedgerTransitionRequest.model_validate(request.model_dump(mode="python"))
    if projection is None:
        if prior_event is not None:
            raise ValueError("prior event must be absent when projection is absent")
    else:
        if prior_event is None:
            raise ValueError("prior event is required when projection exists")
        projection = CampaignLedgerProjection.model_validate(projection.model_dump(mode="python"))
        prior_event = CampaignLedgerEvent.model_validate(prior_event.model_dump(mode="python"))
        _validate_standalone_event(prior_event)
        if prior_event.event_sha256 != campaign_ledger_event_sha256(prior_event):
            raise ValueError("prior event hash does not match canonical event")
        expected_projection = _projection_from_event(prior_event)
        if projection != expected_projection:
            raise ValueError("projection does not match prior event")
    _validate_transition_request(projection, request)
    previous_state = projection.state if projection is not None else None
    current_state = _TRANSITIONS[previous_state][request.action]
    existing_refs = projection.refs if projection is not None else CampaignLedgerReferences()
    cumulative_refs = _merge_references(
        existing_refs,
        request.refs,
        action=request.action,
        input_frozen=projection is not None
        and projection.state
        in {
            CampaignLedgerState.SUBMITTED,
            CampaignLedgerState.RUNNING,
            CampaignLedgerState.SCHEDULER_COMPLETED,
            CampaignLedgerState.COLLECTED,
            CampaignLedgerState.PARSED,
            CampaignLedgerState.FAILED,
            CampaignLedgerState.CANCELLED,
        },
    )
    ref_additions = _reference_delta(existing_refs, cumulative_refs)
    _validate_action_evidence(request.action, cumulative_refs, ref_additions)
    parent_lineage = projection.parent_lineage if projection is not None else request.parent_lineage
    data = {
        "campaign_id": request.campaign_id,
        "task_key": request.task_key,
        "aggregate_version": request.expected_version + 1,
        "previous_state": previous_state,
        "current_state": current_state,
        "action": request.action,
        "actor": request.actor,
        "reason": request.reason,
        "occurred_at": request.occurred_at,
        "idempotency_key": request.idempotency_key,
        "request_sha256": campaign_ledger_request_sha256(request),
        "previous_event_sha256": prior_event.event_sha256 if prior_event else None,
        "event_sha256": "0" * 64,
        "parent_lineage": parent_lineage,
        "refs": cumulative_refs,
        "allowed_actions": allowed_campaign_ledger_actions(current_state),
    }
    provisional = CampaignLedgerEvent.model_validate(data)
    event = provisional.model_copy(
        update={"event_sha256": campaign_ledger_event_sha256(provisional)}
    )
    return CampaignLedgerTransitionResult(
        event=event,
        projection=_projection_from_event(event),
    )


def rebuild_campaign_ledger_projection(
    events: list[CampaignLedgerEvent] | tuple[CampaignLedgerEvent, ...],
) -> CampaignLedgerProjection:
    if not events:
        raise ValueError("event replay requires at least one event")
    projection: CampaignLedgerProjection | None = None
    idempotency_requests: dict[str, str] = {}
    for event in events:
        event = CampaignLedgerEvent.model_validate(event.model_dump(mode="python"))
        previous_request_hash = idempotency_requests.get(event.idempotency_key)
        if previous_request_hash is not None:
            if previous_request_hash == event.request_sha256:
                raise ValueError("duplicate idempotency key")
            raise ValueError("idempotency key conflict")
        idempotency_requests[event.idempotency_key] = event.request_sha256
        if event.event_sha256 != campaign_ledger_event_sha256(event):
            raise ValueError("event hash does not match canonical event")
        _validate_replay_event(projection, event)
        projection = _projection_from_event(event)
    if projection is None:  # pragma: no cover - guarded by the non-empty event check.
        raise ValueError("event replay requires at least one event")
    return projection


def _validate_transition_request(
    projection: CampaignLedgerProjection | None,
    request: CampaignLedgerTransitionRequest,
) -> None:
    previous_state = projection.state if projection is not None else None
    if projection is not None and projection.allowed_actions != allowed_campaign_ledger_actions(
        projection.state
    ):
        raise ValueError("projection allowed actions are not derived from state")
    if request.expected_version != (projection.aggregate_version if projection else 0):
        raise ValueError("aggregate version does not match expected version")
    if projection is not None and (request.campaign_id, request.task_key) != (
        projection.campaign_id,
        projection.task_key,
    ):
        raise ValueError("campaign ledger aggregate key cannot change")
    if request.action not in _TRANSITIONS[previous_state]:
        raise ValueError(f"action {request.action.value} is not allowed from {previous_state}")
    if projection is None:
        if request.parent_lineage is not None and request.action != CampaignLedgerAction.REGISTER:
            raise ValueError("parent lineage can only be bound when registering")
    elif request.parent_lineage is not None:
        raise ValueError("parent lineage can only be bound when registering")
    if request.refs.output_refs and request.action not in {
        CampaignLedgerAction.COLLECT,
        CampaignLedgerAction.PARSE,
    }:
        raise ValueError("output refs can only be added by collection or parsing")
    if request.parent_lineage is not None and (
        request.parent_lineage.campaign_id,
        request.parent_lineage.task_key,
    ) == (request.campaign_id, request.task_key):
        raise ValueError("campaign ledger aggregate cannot be its own parent")


def _validate_replay_event(
    projection: CampaignLedgerProjection | None, event: CampaignLedgerEvent
) -> None:
    _validate_standalone_event(event)
    expected_version = projection.aggregate_version + 1 if projection else 1
    expected_state = projection.state if projection else None
    if projection is not None and (event.campaign_id, event.task_key) != (
        projection.campaign_id,
        projection.task_key,
    ):
        raise ValueError("campaign ledger aggregate key cannot change during replay")
    if event.aggregate_version != expected_version:
        raise ValueError("event aggregate version is not contiguous")
    if event.previous_state != expected_state:
        raise ValueError("event previous state does not match projection")
    if event.action not in _TRANSITIONS[expected_state]:
        raise ValueError("event action is not allowed from previous state")
    if event.current_state != _TRANSITIONS[expected_state][event.action]:
        raise ValueError("event current state does not match action")
    if event.allowed_actions != allowed_campaign_ledger_actions(event.current_state):
        raise ValueError("event allowed actions are not derived from state")
    expected_previous_hash = projection.last_event_sha256 if projection else None
    if event.previous_event_sha256 != expected_previous_hash:
        raise ValueError("previous event hash does not match projection")
    if projection is None:
        if event.action != CampaignLedgerAction.REGISTER:
            raise ValueError("first event must register an aggregate")
    else:
        if event.parent_lineage != projection.parent_lineage:
            raise ValueError("parent lineage cannot change")
        additions = _reference_delta(projection.refs, event.refs)
        cumulative_refs = _merge_references(
            projection.refs,
            additions,
            action=event.action,
            input_frozen=projection.state
            in {
                CampaignLedgerState.SUBMITTED,
                CampaignLedgerState.RUNNING,
                CampaignLedgerState.SCHEDULER_COMPLETED,
                CampaignLedgerState.COLLECTED,
                CampaignLedgerState.PARSED,
                CampaignLedgerState.FAILED,
                CampaignLedgerState.CANCELLED,
            },
        )
        _validate_action_evidence(event.action, cumulative_refs, additions)
    if projection is None:
        empty_refs = CampaignLedgerReferences()
        additions = _reference_delta(empty_refs, event.refs)
        cumulative_refs = _merge_references(
            empty_refs,
            additions,
            action=event.action,
            input_frozen=False,
        )
        _validate_action_evidence(event.action, cumulative_refs, additions)


def _validate_standalone_event(event: CampaignLedgerEvent) -> None:
    transitions = _TRANSITIONS[event.previous_state]
    if event.action not in transitions or transitions[event.action] != event.current_state:
        raise ValueError("event state transition does not match action")
    if event.allowed_actions != allowed_campaign_ledger_actions(event.current_state):
        raise ValueError("event allowed actions are not derived from state")
    if event.parent_lineage is not None and (
        event.parent_lineage.campaign_id,
        event.parent_lineage.task_key,
    ) == (event.campaign_id, event.task_key):
        raise ValueError("campaign ledger aggregate cannot be its own parent")


def _projection_from_event(event: CampaignLedgerEvent) -> CampaignLedgerProjection:
    return CampaignLedgerProjection(
        campaign_id=event.campaign_id,
        task_key=event.task_key,
        aggregate_version=event.aggregate_version,
        state=event.current_state,
        allowed_actions=event.allowed_actions,
        last_event_sha256=event.event_sha256,
        parent_lineage=event.parent_lineage,
        refs=event.refs,
    )


def _validate_action_evidence(
    action: CampaignLedgerAction,
    cumulative: CampaignLedgerReferences,
    additions: CampaignLedgerReferences,
) -> None:
    if action == CampaignLedgerAction.REGISTER and not cumulative.lineage_refs:
        raise ValueError("register requires cumulative lineage refs")
    if action == CampaignLedgerAction.AUTHORIZE and not additions.authorization_refs:
        raise ValueError("authorize requires new authorization refs")
    if action == CampaignLedgerAction.SUBMIT:
        if not cumulative.authorization_refs or not cumulative.input_refs:
            raise ValueError("submit requires cumulative authorization and input refs")
        if not (
            additions.runner_receipt_refs
            and additions.submission_receipt_refs
            and additions.scheduler_job_refs
        ):
            raise ValueError(
                "submit requires new runner, submission receipt, and scheduler job refs"
            )
    if action in {CampaignLedgerAction.START, CampaignLedgerAction.COMPLETE_SCHEDULER}:
        if not (
            cumulative.authorization_refs
            and cumulative.input_refs
            and cumulative.runner_receipt_refs
            and cumulative.submission_receipt_refs
            and cumulative.scheduler_job_refs
        ):
            raise ValueError("scheduler progress requires cumulative submission evidence")
        if not additions.evidence_refs:
            raise ValueError("scheduler progress requires new evidence refs")
    if action == CampaignLedgerAction.COLLECT and not additions.output_refs:
        raise ValueError("collect requires new output refs")
    if action == CampaignLedgerAction.PARSE:
        if not cumulative.output_refs:
            raise ValueError("parse requires cumulative output refs")
        if not additions.evidence_refs:
            raise ValueError("parse requires new evidence refs")


def _merge_references(
    existing: CampaignLedgerReferences,
    additions: CampaignLedgerReferences,
    *,
    action: CampaignLedgerAction,
    input_frozen: bool,
) -> CampaignLedgerReferences:
    if input_frozen and additions.input_refs:
        _append_refs(existing.input_refs, additions.input_refs)
        existing_input_ids = {ref.ref_id for ref in existing.input_refs}
        if any(ref.ref_id not in existing_input_ids for ref in additions.input_refs):
            raise ValueError("input refs are frozen after submission")
    if additions.output_refs and action not in {
        CampaignLedgerAction.COLLECT,
        CampaignLedgerAction.PARSE,
    }:
        raise ValueError("output refs can only be added by collection or parsing")
    groups = {
        name: _append_refs(existing_refs, additions._all_ref_groups()[name])
        for name, existing_refs in existing._all_ref_groups().items()
    }
    return CampaignLedgerReferences(**groups)


def _reference_delta(
    existing: CampaignLedgerReferences, cumulative: CampaignLedgerReferences
) -> CampaignLedgerReferences:
    deltas: dict[str, tuple[CampaignLedgerReference, ...]] = {}
    for name, old_refs in existing._all_ref_groups().items():
        old_by_id = {ref.ref_id: ref for ref in old_refs}
        additions: list[CampaignLedgerReference] = []
        for ref in cumulative._all_ref_groups()[name]:
            previous = old_by_id.get(ref.ref_id)
            if previous is None:
                additions.append(ref)
            elif previous != ref:
                raise ValueError(f"reference {ref.ref_id} cannot be rebound")
        if any(
            ref.ref_id not in {item.ref_id for item in cumulative._all_ref_groups()[name]}
            for ref in old_refs
        ):
            raise ValueError("existing references cannot be removed")
        deltas[name] = tuple(additions)
    return CampaignLedgerReferences(**deltas)


def _append_refs(
    existing: tuple[CampaignLedgerReference, ...],
    additions: tuple[CampaignLedgerReference, ...],
) -> tuple[CampaignLedgerReference, ...]:
    by_id = {ref.ref_id: ref for ref in existing}
    merged = list(existing)
    for ref in additions:
        previous = by_id.get(ref.ref_id)
        if previous is None:
            by_id[ref.ref_id] = ref
            merged.append(ref)
        elif previous != ref:
            raise ValueError(f"reference {ref.ref_id} cannot be rebound")
    return tuple(merged)


def _validate_ref_group(refs: tuple[CampaignLedgerReference, ...]) -> None:
    by_id: dict[str, CampaignLedgerReference] = {}
    for ref in refs:
        previous = by_id.get(ref.ref_id)
        if previous is not None:
            raise ValueError(f"duplicate reference id: {ref.ref_id}")
        by_id[ref.ref_id] = ref


def _normalize_occurred_at(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("occurred_at must be timezone-aware")
    return value.astimezone(UTC)


def _canonical_json_bytes(payload: object) -> bytes:
    return (
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")
