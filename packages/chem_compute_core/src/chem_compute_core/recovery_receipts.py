"""Small, immutable receipts for recovery proposals and task completion."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CompletionOutputReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    receipt_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    attempt_id: str = Field(min_length=1)
    source: Literal["artifact_collection", "qualification"]
    output_refs: tuple[str, ...] = ()
    qualification_receipt_ref: str | None = None
    evidence_ceiling: str = "output_collection_only"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def validate_evidence(self) -> CompletionOutputReceipt:
        if self.source == "artifact_collection" and not self.output_refs:
            raise ValueError("artifact_collection_receipt_requires_output_refs")
        if self.source == "qualification" and not self.qualification_receipt_ref:
            raise ValueError("qualification_receipt_ref_required")
        if any(not ref.strip() for ref in self.output_refs):
            raise ValueError("completion_output_refs_must_be_nonempty")
        if len(set(self.output_refs)) != len(self.output_refs):
            raise ValueError("completion_output_refs_must_be_unique")
        return self


class RecoveryProposalReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    proposal_id: str = Field(min_length=1)
    parent_task_id: str | None = None
    parent_run_id: str | None = None
    parent_attempt_id: str | None = None
    failure_class: str = Field(min_length=1)
    suggested_action: str = Field(min_length=1)
    expected_side_effects: tuple[str, ...] = Field(min_length=1)
    authorization_required: Literal[True] = True
    admitted_scopes: tuple[str, ...] = ()
    max_attempts: int = Field(ge=0)
    attempts_used: int = Field(ge=0)
    correction_budget: int = Field(ge=0)
    corrections_used: int = Field(ge=0)
    evidence_ceiling: str = Field(min_length=1)
    failure_snapshot_id: str | None = None
    failure_snapshot_sha256: str | None = None
    blockers: tuple[str, ...] = ()
    side_effects_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_proposal(self) -> RecoveryProposalReceipt:
        blockers = list(self.blockers)
        for name, value in (
            ("parent_task_id_missing", self.parent_task_id),
            ("parent_run_id_missing", self.parent_run_id),
            ("parent_attempt_id_missing", self.parent_attempt_id),
        ):
            if not value or not value.strip():
                blockers.append(name)
        if not self.admitted_scopes:
            blockers.append("isolated_scope_required")
        if not self.failure_snapshot_id or not self.failure_snapshot_sha256:
            blockers.append("fresh_failure_snapshot_required")
        elif not _is_sha256(self.failure_snapshot_sha256):
            raise ValueError("failure_snapshot_sha256_invalid")
        if self.attempts_used >= self.max_attempts:
            blockers.append("recovery_attempt_limit_reached")
        if self.corrections_used > self.correction_budget:
            blockers.append("recovery_correction_budget_exceeded")
        if tuple(dict.fromkeys(blockers)) != self.blockers:
            object.__setattr__(self, "blockers", tuple(dict.fromkeys(blockers)))
        if not self.expected_side_effects or any(not item.strip() for item in self.expected_side_effects):
            raise ValueError("expected_side_effects_must_be_nonempty")
        return self


class RecoveryActionDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    proposal_id: str
    status: Literal["authorized", "blocked"]
    blockers: tuple[str, ...] = ()
    authorization_ref: str | None = None
    isolated_scope: str | None = None
    new_attempt_id: str | None = None
    side_effects_performed: Literal[False] = False


class RecoveryAttemptReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    attempt_id: str = Field(min_length=1)
    parent_task_id: str = Field(min_length=1)
    parent_run_id: str = Field(min_length=1)
    previous_attempt_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    input_sha256: str
    input_hash_source: Literal[
        "local_verified", "remote_verified", "fixture_observed", "caller_attested"
    ] = "caller_attested"
    output_sha256: dict[str, str] = Field(default_factory=dict)
    argv: tuple[str, ...] = Field(min_length=1)
    paths: dict[str, str] = Field(min_length=1)
    scheduler_job_id: str | None = None
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    cleanup_status: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    isolated_scope: str = Field(min_length=1)
    output_hash_status: Literal["complete", "pending"] = "pending"

    @model_validator(mode="after")
    def validate_attempt(self) -> RecoveryAttemptReceipt:
        if self.attempt_id == self.previous_attempt_id:
            raise ValueError("recovery_attempt_id_must_be_new")
        if not _is_sha256(self.input_sha256):
            raise ValueError("recovery_input_sha256_invalid")
        if any(not _is_sha256(digest) for digest in self.output_sha256.values()):
            raise ValueError("recovery_output_sha256_invalid")
        if self.output_hash_status == "complete" and not self.output_sha256:
            raise ValueError("completed_output_hashes_required")
        if any(not item.strip() for item in self.argv):
            raise ValueError("recovery_argv_must_be_nonempty")
        if any(not key.strip() or not value.strip() for key, value in self.paths.items()):
            raise ValueError("recovery_paths_must_be_nonempty")
        return self


def build_completion_output_receipt(
    *,
    task_id: str,
    run_id: str,
    attempt_id: str,
    output_refs: Sequence[str] = (),
    qualification_receipt_ref: str | None = None,
    created_at: datetime | None = None,
) -> CompletionOutputReceipt:
    issued_at = created_at or datetime.now(UTC)
    source: Literal["artifact_collection", "qualification"] = (
        "qualification" if qualification_receipt_ref else "artifact_collection"
    )
    payload = {
        "task_id": task_id,
        "run_id": run_id,
        "attempt_id": attempt_id,
        "source": source,
        "output_refs": list(output_refs),
        "qualification_receipt_ref": qualification_receipt_ref,
        "created_at": issued_at.isoformat(),
    }
    receipt_id = "completion-output." + hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return CompletionOutputReceipt(
        receipt_id=receipt_id,
        task_id=task_id,
        run_id=run_id,
        attempt_id=attempt_id,
        source=source,
        output_refs=tuple(output_refs),
        qualification_receipt_ref=qualification_receipt_ref,
        created_at=issued_at,
    )


def checked_completion_output_receipt(
    *,
    task_id: str,
    run_id: str | None,
    attempt_id: str | None,
    output_refs: Sequence[str],
    receipt: CompletionOutputReceipt | Mapping[str, object] | None = None,
) -> CompletionOutputReceipt:
    """Mint or validate the receipt that is allowed to release dependents."""
    if not run_id or not attempt_id:
        raise ValueError("completion_attempt_identity_required")
    if not output_refs:
        raise ValueError("completion_output_refs_required")
    checked = CompletionOutputReceipt.model_validate(
        receipt
        or build_completion_output_receipt(
            task_id=task_id,
            run_id=run_id,
            attempt_id=attempt_id,
            output_refs=output_refs,
        )
    )
    if checked.source != "artifact_collection":
        raise ValueError("queue_completion_requires_artifact_collection")
    blockers = completion_receipt_blockers(
        {
            "state": "completed",
            "run_id": run_id,
            "attempt_id": attempt_id,
            "completion_receipt": checked,
            "produced_evidence_refs": output_refs,
        },
        dependency_task_id=task_id,
    )
    if blockers:
        raise ValueError("invalid_completion_receipt:" + ",".join(blockers))
    return checked


def build_recovery_proposal(
    *,
    parent_task_id: str | None,
    parent_run_id: str | None,
    parent_attempt_id: str | None,
    failure_class: str,
    suggested_action: str,
    expected_side_effects: Sequence[str],
    admitted_scopes: Sequence[str] = (),
    max_attempts: int = 1,
    attempts_used: int = 0,
    correction_budget: int = 0,
    corrections_used: int = 0,
    evidence_ceiling: str = "recovery_advice_only",
    failure_snapshot_id: str | None = None,
    failure_snapshot_sha256: str | None = None,
    blockers: Sequence[str] = (),
) -> RecoveryProposalReceipt:
    payload = {
        "parent_task_id": parent_task_id,
        "parent_run_id": parent_run_id,
        "parent_attempt_id": parent_attempt_id,
        "failure_class": failure_class,
        "suggested_action": suggested_action,
        "expected_side_effects": list(expected_side_effects),
        "admitted_scopes": list(admitted_scopes),
        "max_attempts": max_attempts,
        "attempts_used": attempts_used,
        "correction_budget": correction_budget,
        "corrections_used": corrections_used,
        "evidence_ceiling": evidence_ceiling,
        "failure_snapshot_id": failure_snapshot_id,
        "failure_snapshot_sha256": failure_snapshot_sha256,
        "blockers": list(blockers),
    }
    proposal_id = "recovery-proposal." + hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return RecoveryProposalReceipt(
        proposal_id=proposal_id,
        parent_task_id=parent_task_id,
        parent_run_id=parent_run_id,
        parent_attempt_id=parent_attempt_id,
        failure_class=failure_class,
        suggested_action=suggested_action,
        expected_side_effects=tuple(expected_side_effects),
        admitted_scopes=tuple(admitted_scopes),
        max_attempts=max_attempts,
        attempts_used=attempts_used,
        correction_budget=correction_budget,
        corrections_used=corrections_used,
        evidence_ceiling=evidence_ceiling,
        failure_snapshot_id=failure_snapshot_id,
        failure_snapshot_sha256=failure_snapshot_sha256,
        blockers=tuple(blockers),
    )


def evaluate_recovery_action(
    proposal: RecoveryProposalReceipt,
    *,
    authorization_ref: str | None,
    isolated_scope: str | None,
    parent_state: str,
    dependency_states: Sequence[str] = (),
    failure_snapshot_id: str | None,
    failure_snapshot_sha256: str | None,
    snapshot_fresh: bool,
    attempts_used: int,
    corrections_used: int,
    new_attempt_id: str | None,
    prior_attempt_ids: Sequence[str] = (),
    parent_task_id: str | None = None,
    parent_run_id: str | None = None,
    parent_attempt_id: str | None = None,
) -> RecoveryActionDecision:
    blockers = list(proposal.blockers)
    if not authorization_ref:
        blockers.append("authorization_required")
    if not isolated_scope or isolated_scope not in proposal.admitted_scopes:
        blockers.append("isolated_scope_mismatch")
    for label, observed, expected in (
        ("parent_task_id", parent_task_id, proposal.parent_task_id),
        ("parent_run_id", parent_run_id, proposal.parent_run_id),
        ("parent_attempt_id", parent_attempt_id, proposal.parent_attempt_id),
    ):
        if expected and not observed:
            blockers.append(f"{label}_required_for_action")
        elif observed is not None and observed != expected:
            blockers.append(f"{label}_mismatch")
    if parent_state.casefold() in {"cancelled", "canceled"}:
        blockers.append("parent_cancelled")
    elif parent_state.casefold() in {"unknown", "unavailable", "pending", "running"}:
        blockers.append("parent_state_unresolved")
    elif parent_state.casefold() != "failed":
        blockers.append("parent_failure_not_confirmed")
    for state in dependency_states:
        normalized = state.casefold()
        if normalized in {"failed", "cancelled", "canceled"}:
            blockers.append("dependency_parent_failed_or_cancelled")
        elif normalized not in {"completed", "done", "closed"}:
            blockers.append("dependency_parent_unresolved")
    if (
        not snapshot_fresh
        or failure_snapshot_id != proposal.failure_snapshot_id
        or failure_snapshot_sha256 != proposal.failure_snapshot_sha256
    ):
        blockers.append("failure_snapshot_stale_or_mismatched")
    if max(attempts_used, proposal.attempts_used) >= proposal.max_attempts:
        blockers.append("recovery_attempt_limit_reached")
    if max(corrections_used, proposal.corrections_used) > proposal.correction_budget:
        blockers.append("recovery_correction_budget_exceeded")
    if not new_attempt_id or new_attempt_id == proposal.parent_attempt_id:
        blockers.append("new_attempt_identity_required")
    if new_attempt_id and new_attempt_id in prior_attempt_ids:
        blockers.append("attempt_identity_reused")
    normalized_blockers = tuple(dict.fromkeys(blockers))
    return RecoveryActionDecision(
        proposal_id=proposal.proposal_id,
        status="blocked" if normalized_blockers else "authorized",
        blockers=normalized_blockers,
        authorization_ref=authorization_ref,
        isolated_scope=isolated_scope,
        new_attempt_id=new_attempt_id,
    )


def completion_receipt_blockers(
    parent: Mapping[str, object], *, dependency_task_id: str
) -> tuple[str, ...]:
    blockers: list[str] = []
    state = str(parent.get("state") or "unknown").casefold()
    if state not in {"completed", "done", "closed"}:
        blockers.append(f"dependency_parent_{state}")
    if parent.get("snapshot_stale") is True or str(parent.get("freshness_status") or "").casefold() in {
        "stale",
        "expired",
    }:
        blockers.append("dependency_snapshot_stale")
    run_id = str(parent.get("run_id") or "")
    attempt_id = str(parent.get("attempt_id") or "")
    if not run_id:
        blockers.append("dependency_parent_run_id_missing")
    if not attempt_id:
        blockers.append("dependency_parent_attempt_id_missing")
    raw_receipt = parent.get("completion_receipt")
    if not isinstance(raw_receipt, (CompletionOutputReceipt, Mapping)):
        blockers.append("dependency_completion_receipt_missing")
        return tuple(dict.fromkeys(blockers))
    try:
        receipt = CompletionOutputReceipt.model_validate(raw_receipt)
    except (TypeError, ValueError):
        blockers.append("dependency_completion_receipt_invalid")
        return tuple(dict.fromkeys(blockers))
    if receipt.task_id != dependency_task_id:
        blockers.append("dependency_completion_task_mismatch")
    if run_id and receipt.run_id != run_id:
        blockers.append("dependency_completion_run_mismatch")
    if attempt_id and receipt.attempt_id != attempt_id:
        blockers.append("dependency_completion_attempt_mismatch")
    produced = parent.get("produced_evidence_refs")
    if produced is None:
        produced = parent.get("evidence_refs")
    if isinstance(produced, Sequence) and not isinstance(produced, (str, bytes)):
        produced_refs = {str(ref) for ref in produced if isinstance(ref, str)}
        if receipt.source == "artifact_collection" and not set(receipt.output_refs).issubset(
            produced_refs
        ):
            blockers.append("dependency_completion_output_mismatch")
    return tuple(dict.fromkeys(blockers))


def _is_sha256(value: str) -> bool:
    return len(value) == 64 and all(character in "0123456789abcdef" for character in value)


def new_queue_attempt_id() -> str:
    return f"queue-attempt.{uuid4().hex}"
