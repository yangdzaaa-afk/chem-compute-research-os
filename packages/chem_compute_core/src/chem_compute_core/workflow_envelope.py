"""JSON-safe workflow plan, stage receipt, and handoff contracts.

These models describe and project workflow data. They do not dispatch tools,
persist state, or authorize execution.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.stage_response import stage_response_from_payload

WorkflowState = Literal[
    "planned",
    "ready",
    "running",
    "waiting",
    "completed",
    "failed",
    "cancelled",
    "blocked",
]
SideEffectLevel = Literal["none", "read_only", "local_write", "remote_write", "process_execution"]
QualificationCeiling = Literal[
    "not_qualified",
    "dry_run",
    "fixture_only",
    "engineering_validation",
    "scientific_qualification",
    "claim_release",
]

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,255}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_STATE_ALIASES: dict[str, WorkflowState] = {
    "planned": "planned",
    "ready": "ready",
    "running": "running",
    "waiting": "waiting",
    "queued": "waiting",
    "pending": "waiting",
    "submitted": "waiting",
    "executing": "running",
    "completed": "completed",
    "complete": "completed",
    "ok": "completed",
    "succeeded": "completed",
    "collected": "completed",
    "done": "completed",
    "closed": "completed",
    "failed": "failed",
    "cancelled": "cancelled",
    "canceled": "cancelled",
    "blocked": "blocked",
    "review": "blocked",
    "partial_failed": "failed",
    "needs_information": "blocked",
    "preview": "planned",
    "dry_run": "planned",
    "dry-run": "planned",
}
_CEILING_RANK = {
    "not_qualified": 0,
    "dry_run": 0,
    "fixture_only": 0,
    "engineering_validation": 1,
    "scientific_qualification": 2,
    "claim_release": 3,
}


class _JsonDto(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", revalidate_instances="always")

    def to_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))


class OutputRef(_JsonDto):
    """A content-addressed output bound to the attempt that produced it."""

    workflow_id: str
    recipe_id: str
    stage_id: str
    attempt_id: str
    ref_id: str
    sha256: str
    media_type: str | None = None

    @field_validator("workflow_id", "recipe_id", "stage_id", "attempt_id")
    @classmethod
    def _validate_identity(cls, value: str) -> str:
        return _require_id(value)

    @field_validator("ref_id")
    @classmethod
    def _validate_ref_id(cls, value: str) -> str:
        return _require_ref(value)

    @field_validator("sha256")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        normalized = value.lower()
        if not _SHA256_RE.fullmatch(normalized):
            raise ValueError("sha256 must be a 64-character hexadecimal digest")
        return normalized

    @field_validator("media_type")
    @classmethod
    def _validate_media_type(cls, value: str | None) -> str | None:
        return _optional_token(value)


class StageSpec(_JsonDto):
    workflow_id: str
    recipe_id: str
    stage_id: str
    tool_name: str
    depends_on: tuple[str, ...] = ()
    after_terminal: tuple[str, ...] = ()
    input_refs: tuple[str, ...] = ()
    input_hash: str | None = None
    side_effect_level: SideEffectLevel = "none"

    @field_validator("workflow_id", "recipe_id", "stage_id")
    @classmethod
    def _validate_identity(cls, value: str) -> str:
        return _require_id(value)

    @field_validator("tool_name")
    @classmethod
    def _validate_tool_name(cls, value: str) -> str:
        return _require_id(value)

    @field_validator("depends_on", "after_terminal")
    @classmethod
    def _validate_dependencies(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        checked = tuple(_require_id(value) for value in values)
        if len(set(checked)) != len(checked):
            raise ValueError("stage dependencies must be unique")
        return checked

    @field_validator("input_refs")
    @classmethod
    def _validate_input_refs(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        checked = tuple(_require_ref(value) for value in values)
        if len(set(checked)) != len(checked):
            raise ValueError("input refs must be unique")
        return checked

    @field_validator("input_hash")
    @classmethod
    def _validate_input_hash(cls, value: str | None) -> str | None:
        return _optional_hash(value)

    @model_validator(mode="after")
    def _validate_dependency_edges(self) -> StageSpec:
        if set(self.depends_on) & set(self.after_terminal):
            raise ValueError("stage dependency edges must be unique across dependency types")
        return self

    @classmethod
    def from_autonomous_tool_step(
        cls,
        tool_step: object,
        *,
        workflow_id: str,
        recipe_id: str,
    ) -> StageSpec:
        """Project an AutonomousToolStep-like object without importing campaign."""
        values = _mapping_from_object(tool_step)
        step_id = values.get("step_id")
        tool_name = values.get("tool_name")
        if not isinstance(step_id, str) or not isinstance(tool_name, str):
            raise ValueError("autonomous tool step is missing step_id or tool_name")
        depends_on = values.get("depends_on", ())
        after_terminal = values.get("after_terminal", ())
        if not isinstance(depends_on, Sequence) or isinstance(depends_on, (str, bytes)):
            raise ValueError("autonomous tool step dependencies are invalid")
        if not isinstance(after_terminal, Sequence) or isinstance(after_terminal, (str, bytes)):
            raise ValueError("autonomous terminal dependencies are invalid")
        return cls(
            workflow_id=workflow_id,
            recipe_id=recipe_id,
            stage_id=step_id,
            tool_name=tool_name,
            depends_on=tuple(depends_on),
            after_terminal=tuple(after_terminal),
            side_effect_level=_side_effect_from_step(values),
        )


class WorkflowPlan(_JsonDto):
    workflow_id: str
    recipe_id: str
    stages: tuple[StageSpec, ...] = Field(default_factory=tuple)
    state: WorkflowState = "planned"
    preview: bool = False
    qualification_ceiling: QualificationCeiling = "not_qualified"
    legacy_status: str | None = None

    @field_validator("workflow_id", "recipe_id")
    @classmethod
    def _validate_identity(cls, value: str) -> str:
        return _require_id(value)

    @field_validator("legacy_status")
    @classmethod
    def _validate_legacy_status(cls, value: str | None) -> str | None:
        return _optional_token(value)

    @model_validator(mode="after")
    def _validate_stages(self) -> WorkflowPlan:
        stage_ids = [stage.stage_id for stage in self.stages]
        if len(stage_ids) != len(set(stage_ids)):
            raise ValueError("workflow stage ids must be unique")
        known = set(stage_ids)
        for stage in self.stages:
            if (stage.workflow_id, stage.recipe_id) != (self.workflow_id, self.recipe_id):
                raise ValueError("workflow stage identity mismatch")
            dependencies = stage.depends_on + stage.after_terminal
            if set(dependencies) - known:
                raise ValueError("workflow stage has an unknown dependency")
            if len(set(dependencies)) != len(dependencies):
                raise ValueError("workflow stage dependencies must be unique")
            if stage.stage_id in dependencies:
                raise ValueError("workflow stage cannot depend on itself")
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(stage_id: str) -> None:
            if stage_id in visiting:
                raise ValueError("workflow stage dependencies contain a cycle")
            if stage_id in visited:
                return
            visiting.add(stage_id)
            current = next(stage for stage in self.stages if stage.stage_id == stage_id)
            for dependency in current.depends_on + current.after_terminal:
                visit(dependency)
            visiting.remove(stage_id)
            visited.add(stage_id)

        for stage_id in stage_ids:
            visit(stage_id)
        if self.preview and self.state not in {"planned", "ready", "blocked"}:
            raise ValueError("preview plans cannot represent an active or terminal execution")
        ceiling = "dry_run" if self.preview else "not_qualified"
        if self.qualification_ceiling != ceiling:
            object.__setattr__(self, "qualification_ceiling", ceiling)
        return self


class StageReceipt(_JsonDto):
    workflow_id: str
    recipe_id: str
    stage_id: str
    attempt_id: str
    predecessor_refs: tuple[str, ...] = ()
    input_refs: tuple[OutputRef, ...] = ()
    input_hash: str | None = None
    output_refs: tuple[OutputRef, ...] = ()
    input_identity: dict[str, dict[str, Any]] = Field(default_factory=dict)
    result_summary: dict[str, Any] = Field(default_factory=dict)
    state: WorkflowState
    exit_code: int | None = None
    blockers: tuple[str, ...] = ()
    retryable: bool = False
    checkpoint_ref: str | None = None
    next_stage: str | None = None
    next_tool: str | None = None
    qualification_ceiling: QualificationCeiling = "not_qualified"
    side_effect_level: SideEffectLevel = "none"
    continuation_token: str | None = None
    pending_task_run_attempt: str | None = None
    preview: bool = False
    queue_completion_receipt_id: str | None = None
    queue_completion_source: Literal["artifact_collection", "qualification"] | None = None
    queue_output_refs: tuple[str, ...] = ()
    queue_qualification_receipt_ref: str | None = None
    queue_evidence_ceiling: str | None = None
    execution_requested: bool = False
    execution_performed: bool = False
    files_written: bool = False
    process_started: bool = False
    scheduler_accepted: bool = False
    execution_completed: bool = False
    output_collected: bool = False
    legacy_input_hash: str | None = None
    legacy_run_id: str | None = None
    output_parsed: bool = False
    integrity_passed: bool = False
    scientific_qualification_passed: bool = False
    evidence_recorded: bool = False
    claim_release_allowed: bool = False
    source_mode: str = "unknown"
    backend: str | None = None
    legacy_status: str | None = None
    legacy_output_hash: str | None = None

    @field_validator("workflow_id", "recipe_id", "stage_id", "attempt_id")
    @classmethod
    def _validate_identity(cls, value: str) -> str:
        return _require_id(value)

    @field_validator("predecessor_refs")
    @classmethod
    def _validate_predecessors(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        checked = tuple(_require_ref(value) for value in values)
        if len(set(checked)) != len(checked):
            raise ValueError("predecessor refs must be unique")
        return checked

    @field_validator("input_hash")
    @classmethod
    def _validate_hashes(cls, value: str | None) -> str | None:
        return _optional_hash(value)

    @field_validator("legacy_input_hash", "legacy_output_hash")
    @classmethod
    def _validate_legacy_hashes(cls, value: str | None) -> str | None:
        return _optional_token(value)

    @field_validator("checkpoint_ref")
    @classmethod
    def _validate_checkpoint_ref(cls, value: str | None) -> str | None:
        return _optional_ref(value)

    @field_validator("queue_completion_receipt_id")
    @classmethod
    def _validate_queue_receipt_id(cls, value: str | None) -> str | None:
        return _optional_id(value)

    @field_validator("queue_output_refs")
    @classmethod
    def _validate_queue_output_refs(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        refs = tuple(_require_ref(value) for value in values)
        if len(set(refs)) != len(refs):
            raise ValueError("queue output refs must be unique")
        return refs

    @field_validator("queue_qualification_receipt_ref")
    @classmethod
    def _validate_queue_qualification_ref(cls, value: str | None) -> str | None:
        return _optional_ref(value)

    @field_validator("queue_evidence_ceiling")
    @classmethod
    def _validate_queue_evidence_ceiling(cls, value: str | None) -> str | None:
        return _optional_token(value)

    @field_validator("next_stage")
    @classmethod
    def _validate_next_stage(cls, value: str | None) -> str | None:
        return _optional_id(value)

    @field_validator("next_tool", "source_mode", "backend", "legacy_status")
    @classmethod
    def _validate_optional_tokens(cls, value: str | None) -> str | None:
        return _optional_token(value)

    @field_validator("continuation_token", "pending_task_run_attempt", "legacy_run_id")
    @classmethod
    def _validate_continuation_fields(cls, value: str | None) -> str | None:
        return _optional_token(value)

    @field_validator("blockers")
    @classmethod
    def _validate_blockers(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        checked = tuple(_require_text(value, "blocker") for value in values)
        return tuple(dict.fromkeys(checked))

    @model_validator(mode="after")
    def _validate_receipt(self) -> StageReceipt:
        for name, details in self.input_identity.items():
            if (
                not isinstance(name, str)
                or not re.fullmatch(r"(?:[A-Za-z0-9_.-]{1,128}|[0-9]{2,3}/POSCAR)", name)
                or name in {".", ".."}
                or not isinstance(details, dict)
                or set(details) - {"sha256", "bytes"}
                or not isinstance(details.get("sha256"), str)
                or not _SHA256_RE.fullmatch(details["sha256"].lower())
                or (
                    "bytes" in details
                    and (
                        isinstance(details["bytes"], bool)
                        or not isinstance(details["bytes"], int)
                        or details["bytes"] <= 0
                    )
                )
            ):
                raise ValueError("stage receipt input identity is invalid")
        for item in self.output_refs:
            if _output_identity(item) != self.identity:
                raise ValueError("output ref identity does not match its stage attempt")
        if any(
            (item.workflow_id, item.recipe_id) != (self.workflow_id, self.recipe_id)
            for item in self.input_refs
        ):
            raise ValueError("input ref workflow or recipe identity mismatch")
        expected_predecessors = tuple(
            dict.fromkeys(_receipt_ref(item) for item in self.input_refs)
        )
        if self.input_refs:
            if not self.input_hash or self.input_hash != output_refs_sha256(self.input_refs):
                raise ValueError("input refs hash mismatch")
            if self.predecessor_refs != expected_predecessors:
                raise ValueError("predecessor refs do not match input ref producers")
        elif self.predecessor_refs:
            raise ValueError("predecessor refs require input refs")
        if self.state == "waiting" and not (
            self.continuation_token or self.pending_task_run_attempt
        ):
            raise ValueError("waiting receipts require a continuation token or task-run-attempt")
        if self.state != "waiting" and (self.continuation_token or self.pending_task_run_attempt):
            raise ValueError("continuation data is valid only for waiting receipts")
        if self.preview and (
            self.state not in {"planned", "ready", "blocked"}
            or self.side_effect_level not in {"none", "read_only"}
            or self.output_refs
            or self.exit_code is not None
            or self.execution_performed
            or self.files_written
            or self.process_started
            or self.scheduler_accepted
            or self.execution_completed
            or self.output_collected
            or self.output_parsed
            or self.integrity_passed
            or self.scientific_qualification_passed
            or self.claim_release_allowed
        ):
            raise ValueError("preview receipts cannot claim side effects or result qualification")

        stage_response = stage_response_from_payload(
            {
                "stage_response": {
                    "source_mode": self.source_mode,
                    "backend": self.backend,
                    "execution_requested": self.execution_requested,
                    "execution_performed": self.execution_performed,
                    "files_written": self.files_written,
                    "process_started": self.process_started,
                    "scheduler_accepted": self.scheduler_accepted,
                    "execution_completed": self.execution_completed,
                    "output_collected": self.output_collected,
                    "output_parsed": self.output_parsed,
                    "integrity_passed": self.integrity_passed,
                    "scientific_qualification_passed": self.scientific_qualification_passed,
                    "evidence_recorded": self.evidence_recorded,
                    "claim_release_allowed": self.claim_release_allowed,
                    "qualification_ceiling": self.qualification_ceiling,
                    "blockers": list(self.blockers),
                    "run_id": self.legacy_run_id,
                    "attempt_id": self.attempt_id,
                    "input_hash": self.legacy_input_hash or self.input_hash,
                    "output_hash": self.legacy_output_hash or _single_output_hash(self.output_refs),
                    "stage": self.stage_id,
                }
            }
        )
        for field in (
            "execution_requested",
            "execution_performed",
            "files_written",
            "process_started",
            "scheduler_accepted",
            "execution_completed",
            "output_collected",
            "output_parsed",
            "integrity_passed",
            "scientific_qualification_passed",
            "evidence_recorded",
            "claim_release_allowed",
        ):
            object.__setattr__(self, field, stage_response[field])
        object.__setattr__(self, "source_mode", stage_response["source_mode"])
        object.__setattr__(self, "backend", stage_response["backend"])
        object.__setattr__(self, "blockers", tuple(stage_response["blockers"]))
        if _CEILING_RANK[stage_response["qualification_ceiling"]] < _CEILING_RANK[
            self.qualification_ceiling
        ]:
            object.__setattr__(self, "qualification_ceiling", stage_response["qualification_ceiling"])
        if self.scientific_qualification_passed and not (
            self.state == "completed" and self.output_parsed and self.integrity_passed
        ):
            raise ValueError("scientific qualification prerequisites are incomplete")
        if self.claim_release_allowed and not (
            self.scientific_qualification_passed and self.evidence_recorded
        ):
            raise ValueError("claim release prerequisites are incomplete")
        justified_rank = 0
        if self.output_parsed or self.integrity_passed:
            justified_rank = 1
        if self.scientific_qualification_passed:
            justified_rank = 2
        if self.claim_release_allowed:
            justified_rank = 3
        if _CEILING_RANK[self.qualification_ceiling] > justified_rank:
            ceiling = (
                "engineering_validation"
                if justified_rank == 1
                else "scientific_qualification"
                if justified_rank == 2
                else "claim_release"
                if justified_rank == 3
                else "not_qualified"
            )
            object.__setattr__(self, "qualification_ceiling", ceiling)
        if self.preview:
            object.__setattr__(self, "qualification_ceiling", "dry_run")
        return self

    @property
    def identity(self) -> tuple[str, str, str, str]:
        return self.workflow_id, self.recipe_id, self.stage_id, self.attempt_id

    @property
    def receipt_ref(self) -> str:
        return _stage_receipt_ref(self.workflow_id, self.recipe_id, self.stage_id, self.attempt_id)

    def to_legacy_payload(self) -> dict[str, Any]:
        stage_response = stage_response_from_payload(
            {
                "stage_response": {
                    "source_mode": self.source_mode,
                    "backend": self.backend,
                    "attempt_id": self.attempt_id,
                    "run_id": self.legacy_run_id,
                    "input_hash": self.legacy_input_hash or self.input_hash,
                    "output_hash": self.legacy_output_hash or _single_output_hash(self.output_refs),
                    "execution_requested": self.execution_requested,
                    "execution_performed": self.execution_performed,
                    "files_written": self.files_written,
                    "process_started": self.process_started,
                    "scheduler_accepted": self.scheduler_accepted,
                    "execution_completed": self.execution_completed,
                    "output_collected": self.output_collected,
                    "output_parsed": self.output_parsed,
                    "integrity_passed": self.integrity_passed,
                    "scientific_qualification_passed": self.scientific_qualification_passed,
                    "evidence_recorded": self.evidence_recorded,
                    "claim_release_allowed": self.claim_release_allowed,
                    "qualification_ceiling": self.qualification_ceiling,
                    "blockers": list(self.blockers),
                    "stage": self.stage_id,
                }
            }
        )
        payload = self.model_dump(mode="json")
        payload["status"] = self.legacy_status or self.state
        payload["run_id"] = self.legacy_run_id
        payload["input_hash"] = self.legacy_input_hash or self.input_hash
        payload["output_hash"] = self.legacy_output_hash or _single_output_hash(self.output_refs)
        if self.queue_completion_receipt_id is not None:
            payload["completion_receipt"] = {
                "receipt_id": self.queue_completion_receipt_id,
                "task_id": self.stage_id,
                "run_id": self.legacy_run_id,
                "attempt_id": self.attempt_id,
                "source": self.queue_completion_source,
                "output_refs": list(self.queue_output_refs),
                "qualification_receipt_ref": self.queue_qualification_receipt_ref,
                "evidence_ceiling": self.queue_evidence_ceiling,
            }
        payload["stage_response"] = stage_response
        return payload


class NextStageHandoff(_JsonDto):
    workflow_id: str
    recipe_id: str
    predecessor_refs: tuple[str, ...]
    input_refs: tuple[OutputRef, ...]
    input_hash: str
    next_stage: str
    next_tool: str
    router_server: str = "chem-compute"
    recipe_stage_tool: str | None = None
    side_effect_level: SideEffectLevel = "none"
    # Optional projection metadata.  These fields describe how an existing
    # recipe invocation can be reconstructed; they do not authorize it.
    parameter_sources: dict[str, str] = Field(default_factory=dict)
    tool_arguments: dict[str, Any] = Field(default_factory=dict)
    preconditions: tuple[str, ...] = ()
    requires_execution_authorization: bool = False
    evidence_candidate: dict[str, Any] | None = None

    @field_validator("workflow_id", "recipe_id", "next_stage")
    @classmethod
    def _validate_identity(cls, value: str) -> str:
        return _require_id(value)

    @field_validator("next_tool")
    @classmethod
    def _validate_tool_name(cls, value: str) -> str:
        return _require_id(value)

    @field_validator("input_hash")
    @classmethod
    def _validate_input_hash(cls, value: str) -> str:
        normalized = _optional_hash(value)
        if normalized is None:
            raise ValueError("input_hash is required")
        return normalized

    @model_validator(mode="after")
    def _validate_inputs(self) -> NextStageHandoff:
        if not self.input_refs:
            raise ValueError("handoff requires output refs from its predecessor")
        if any(
            (item.workflow_id, item.recipe_id) != (self.workflow_id, self.recipe_id)
            for item in self.input_refs
        ):
            raise ValueError("handoff input ref workflow or recipe identity mismatch")
        if self.input_hash != output_refs_sha256(self.input_refs):
            raise ValueError("handoff input hash mismatch")
        expected = tuple(dict.fromkeys(_receipt_ref(item) for item in self.input_refs))
        if self.predecessor_refs != expected:
            raise ValueError("handoff predecessor refs do not match input producers")
        return self


def output_refs_sha256(refs: Sequence[OutputRef]) -> str:
    """Hash an ordered, canonical list of producer-bound references."""
    checked_refs = [
        OutputRef.model_validate(item.model_dump(mode="python"))
        if isinstance(item, OutputRef)
        else OutputRef.model_validate(item)
        for item in refs
    ]
    payload = [item.model_dump(mode="json") for item in checked_refs]
    encoded = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def build_next_stage_handoff(receipt: StageReceipt, next_stage: StageSpec) -> NextStageHandoff:
    """Pass only validated output refs from one completed attempt to its successor."""
    receipt = StageReceipt.model_validate(receipt.model_dump(mode="python"))
    next_stage = StageSpec.model_validate(next_stage.model_dump(mode="python"))
    if receipt.state != "completed":
        raise ValueError("only completed stage receipts can produce a handoff")
    if (receipt.workflow_id, receipt.recipe_id) != (next_stage.workflow_id, next_stage.recipe_id):
        raise ValueError("handoff workflow or recipe identity mismatch")
    if receipt.stage_id not in next_stage.depends_on + next_stage.after_terminal:
        raise ValueError("next stage does not declare this predecessor")
    if receipt.next_stage is not None and receipt.next_stage != next_stage.stage_id:
        raise ValueError("receipt next_stage identity mismatch")
    if receipt.next_tool is not None and receipt.next_tool != next_stage.tool_name:
        raise ValueError("receipt next_tool identity mismatch")
    if not receipt.output_refs:
        raise ValueError("completed predecessor has no validated output refs")
    ref_ids = tuple(item.ref_id for item in receipt.output_refs)
    if next_stage.input_refs and next_stage.input_refs != ref_ids:
        raise ValueError("next stage input refs differ from predecessor outputs")
    input_hash = output_refs_sha256(receipt.output_refs)
    if next_stage.input_hash is not None and next_stage.input_hash != input_hash:
        raise ValueError("next stage input hash differs from predecessor outputs")
    return NextStageHandoff(
        workflow_id=receipt.workflow_id,
        recipe_id=receipt.recipe_id,
        predecessor_refs=(receipt.receipt_ref,),
        input_refs=receipt.output_refs,
        input_hash=input_hash,
        next_stage=next_stage.stage_id,
        next_tool=next_stage.tool_name,
        side_effect_level=next_stage.side_effect_level,
    )


def resume_waiting_receipt(
    receipt: StageReceipt,
    *,
    attempt_id: str,
    continuation_token: str | None = None,
    task_run_attempt: str | None = None,
) -> StageReceipt:
    """Project a matching continuation into ready state without changing identity."""
    receipt = StageReceipt.model_validate(receipt.model_dump(mode="python"))
    if receipt.state != "waiting":
        raise ValueError("only waiting receipts can be resumed")
    if attempt_id != receipt.attempt_id:
        raise ValueError("resume attempt identity mismatch")
    if receipt.continuation_token and continuation_token != receipt.continuation_token:
        raise ValueError("continuation token mismatch")
    if receipt.pending_task_run_attempt and task_run_attempt != receipt.pending_task_run_attempt:
        raise ValueError("task-run-attempt mismatch")
    return StageReceipt.model_validate(
        receipt.model_dump(mode="python")
        | {
            "state": "ready",
            "continuation_token": None,
            "pending_task_run_attempt": None,
        }
    )


def assert_same_stage_attempt(existing: StageReceipt, candidate: StageReceipt) -> None:
    """Reject late receipt updates that would overwrite another attempt."""
    existing = StageReceipt.model_validate(existing.model_dump(mode="python"))
    candidate = StageReceipt.model_validate(candidate.model_dump(mode="python"))
    if existing.identity != candidate.identity:
        raise ValueError("stage attempt identity mismatch")


def stage_receipt_from_payload(
    payload: object,
    *,
    workflow_id: str | None = None,
    recipe_id: str | None = None,
    stage_id: str | None = None,
    attempt_id: str | None = None,
) -> StageReceipt:
    """Adapt legacy stage, campaign, research-plan, and queue receipt mappings."""
    values = _mapping_from_object(payload)
    nested = values.get("stage_response")
    response = nested if isinstance(nested, Mapping) else values
    queue_receipt = values.get("completion_receipt")
    if queue_receipt is not None:
        queue_receipt = _mapping_from_object(queue_receipt)
        response = {**response, **queue_receipt}
    stored_receipt = values.get("latest_receipt")
    if isinstance(stored_receipt, Mapping):
        values = {**values, **stored_receipt}
        response = stored_receipt
    status_value = _first_string(values, "workflow_state", "state", "lifecycle_status", "status")
    if status_value is None:
        status_value = _first_string(response, "workflow_state", "state", "status")
    normalized_status = status_value.strip().lower().replace(" ", "_") if status_value else None
    preview = normalized_status in {"preview", "dry_run", "dry-run"} or (
        str(response.get("source_mode") or "").lower() in {"preview", "dry_run", "dry-run"}
    )
    if normalized_status is None:
        state: WorkflowState = "planned"
    elif normalized_status not in _STATE_ALIASES:
        raise ValueError("unknown workflow state in legacy receipt")
    else:
        state = _STATE_ALIASES[normalized_status]

    resolved_workflow_id = workflow_id or _first_string(values, "workflow_id", "plan_id")
    resolved_recipe_id = recipe_id or _first_string(values, "recipe_id") or "legacy"
    resolved_stage_id = stage_id or _first_string(
        values,
        *("task_id", "stage_id", "step_id", "current_stage", "next_stage")
        if queue_receipt is not None
        else ("stage_id", "step_id", "current_stage", "next_stage", "task_id"),
    )
    resolved_attempt_id = attempt_id or _first_string(
        values, "attempt_id", "run_id", "task_run_attempt"
    ) or _first_string(response, "attempt_id", "task_run_attempt", "run_id")
    if not all((resolved_workflow_id, resolved_stage_id, resolved_attempt_id)):
        raise ValueError("legacy receipt is missing workflow, stage, or attempt identity")

    queue_fields: dict[str, Any] = {}
    if queue_receipt is not None:
        queue_task_id = _first_string(values, "task_id")
        queue_run_id = _first_string(values, "run_id")
        queue_attempt_id = _first_string(values, "attempt_id")
        if not all((queue_task_id, queue_run_id, queue_attempt_id)):
            raise ValueError("legacy queue completion receipt requires outer task/run/attempt identity")
        assert queue_task_id is not None and queue_run_id is not None and queue_attempt_id is not None
        if (resolved_stage_id, resolved_attempt_id) != (queue_task_id, queue_attempt_id):
            raise ValueError("legacy queue completion identity does not match the outer task")
        queue_fields = _legacy_queue_completion_fields(
            queue_receipt,
            task_id=queue_task_id,
            run_id=queue_run_id,
            attempt_id=queue_attempt_id,
        )

    side_effect_level = _legacy_side_effect(response, values, preview=preview)
    assert resolved_workflow_id is not None and resolved_stage_id is not None and resolved_attempt_id is not None
    output_refs = _legacy_output_refs(values.get("output_refs"), resolved_workflow_id,
                                      resolved_recipe_id, resolved_stage_id, resolved_attempt_id)
    input_refs = _legacy_input_refs(values.get("input_refs"))
    predecessors = values.get("predecessor_refs", ())
    if not isinstance(predecessors, (list, tuple)):
        raise ValueError("legacy predecessor refs are invalid")
    legacy_stage = stage_response_from_payload({**values, "stage_response": response})
    qualification_ceiling = legacy_stage["qualification_ceiling"]
    if qualification_ceiling not in _CEILING_RANK:
        qualification_ceiling = "not_qualified"
    continuation_token = _first_string(values, "continuation_token", "resume_token")
    pending_task = _first_string(values, "pending_task_run_attempt", "task_run_attempt")
    return StageReceipt(
        workflow_id=resolved_workflow_id,
        recipe_id=resolved_recipe_id,
        stage_id=resolved_stage_id,
        attempt_id=resolved_attempt_id,
        predecessor_refs=tuple(predecessors),
        input_refs=input_refs,
        input_hash=_first_hash(values, "input_hash") or _first_hash(response, "input_hash"),
        output_refs=output_refs,
        input_identity=_legacy_input_identity(values.get("input_identity", response.get("input_identity"))),
        state=state,
        exit_code=values.get("exit_code") if isinstance(values.get("exit_code"), int) else None,
        blockers=tuple(legacy_stage.get("blockers", [])),
        retryable=values.get("retryable") is True,
        checkpoint_ref=_first_string(values, "checkpoint_ref"),
        next_stage=_first_string(values, "next_stage"),
        next_tool=_first_string(values, "next_tool", "next_action"),
        qualification_ceiling=qualification_ceiling,
        side_effect_level=side_effect_level,
        continuation_token=continuation_token,
        pending_task_run_attempt=pending_task,
        preview=preview,
        **queue_fields,
        execution_requested=legacy_stage["execution_requested"],
        execution_performed=legacy_stage["execution_performed"],
        files_written=legacy_stage["files_written"],
        process_started=legacy_stage["process_started"],
        scheduler_accepted=legacy_stage["scheduler_accepted"],
        execution_completed=legacy_stage["execution_completed"],
        output_collected=legacy_stage["output_collected"],
        legacy_input_hash=_first_string(response, "input_hash"),
        legacy_run_id=legacy_stage["run_id"],
        output_parsed=legacy_stage["output_parsed"],
        integrity_passed=legacy_stage["integrity_passed"],
        scientific_qualification_passed=legacy_stage["scientific_qualification_passed"],
        evidence_recorded=legacy_stage["evidence_recorded"],
        claim_release_allowed=legacy_stage["claim_release_allowed"],
        source_mode=legacy_stage["source_mode"],
        backend=legacy_stage["backend"],
        legacy_status=status_value,
        legacy_output_hash=_first_string(response, "output_hash"),
    )


def workflow_plan_from_payload(payload: object) -> WorkflowPlan:
    """Validate a stored research-plan or preview mapping as a workflow plan."""
    values = _mapping_from_object(payload)
    workflow_id = _first_string(values, "workflow_id", "plan_id")
    recipe_id = _first_string(values, "recipe_id") or "legacy"
    if not workflow_id:
        raise ValueError("workflow plan is missing workflow_id")
    raw_stages = values.get("stages", values.get("steps", ()))
    if not isinstance(raw_stages, (list, tuple)):
        raise ValueError("workflow plan stages are invalid")
    stages = tuple(
        StageSpec.from_autonomous_tool_step(
            stage,
            workflow_id=workflow_id,
            recipe_id=recipe_id,
        )
        for stage in raw_stages
    )
    status = _first_string(values, "workflow_state", "state", "status")
    state = "planned" if not status else _legacy_state(status)
    preview = values.get("preview") is True or status in {"preview", "dry_run", "dry-run"}
    return WorkflowPlan(
        workflow_id=workflow_id,
        recipe_id=recipe_id,
        stages=stages,
        state=state,
        preview=preview,
        qualification_ceiling=values.get("qualification_ceiling", "dry_run" if preview else "not_qualified"),
        legacy_status=status,
    )


def _legacy_state(value: str) -> WorkflowState:
    normalized = value.strip().lower().replace(" ", "_")
    try:
        return _STATE_ALIASES[normalized]
    except KeyError as exc:
        raise ValueError("unknown workflow state in legacy payload") from exc


def _side_effect_from_step(values: Mapping[str, Any]) -> SideEffectLevel:
    explicit = values.get("side_effect_level")
    if explicit is not None:
        if explicit not in {"none", "read_only", "local_write", "remote_write", "process_execution"}:
            raise ValueError("unknown side-effect level")
        return cast(SideEffectLevel, explicit)
    tool_name = str(values.get("tool_name", ""))
    if tool_name.endswith(("_submit", "_advance", "_adopt", "_recover")):
        return "remote_write"
    if values.get("stage_kind") == "submit":
        return "remote_write"
    if values.get("stage_kind") == "execute":
        return "process_execution"
    if values.get("stage_kind") in {"inspect", "monitor", "analyze", "collect"} or tool_name.endswith(
        ("_status", "_analyze", "_collect", "_tasks", "_assess")
    ):
        return "read_only"
    if tool_name.endswith("_prepare"):
        return "local_write"
    if tool_name.endswith(("_batch", "_free_energy")):
        return "process_execution"
    raise ValueError("autonomous tool side-effect level is unknown")


def _legacy_side_effect(
    response: Mapping[str, Any], values: Mapping[str, Any], *, preview: bool
) -> SideEffectLevel:
    explicit = values.get("side_effect_level", response.get("side_effect_level"))
    if explicit is not None:
        if explicit not in {"none", "read_only", "local_write", "remote_write", "process_execution"}:
            raise ValueError("unknown side-effect level")
        return cast(SideEffectLevel, explicit)
    if preview:
        return "none"
    if (
        response.get("scheduler_accepted") is True
        or response.get("process_started") is True
        or response.get("execution_performed") is True
        or response.get("execution_completed") is True
    ):
        return "process_execution"
    if response.get("files_written") is True:
        return "local_write"
    return "none"


def _legacy_queue_completion_fields(
    value: object, *, task_id: str, run_id: str, attempt_id: str
) -> dict[str, Any]:
    if value is None:
        return {}
    receipt = _mapping_from_object(value)
    receipt_id = _first_string(receipt, "receipt_id")
    source = receipt.get("source")
    if not receipt_id or source not in {"artifact_collection", "qualification"}:
        raise ValueError("legacy queue completion receipt identity or source is invalid")
    if (
        _first_string(receipt, "task_id") != task_id
        or _first_string(receipt, "run_id") != run_id
        or _first_string(receipt, "attempt_id") != attempt_id
    ):
        raise ValueError("legacy queue completion receipt does not match the outer task attempt")
    output_refs = receipt.get("output_refs", ())
    if not isinstance(output_refs, (list, tuple)) or any(
        not isinstance(ref, str) for ref in output_refs
    ):
        raise ValueError("legacy queue completion output refs are invalid")
    qualification_ref = _first_string(receipt, "qualification_receipt_ref")
    if source == "artifact_collection" and not output_refs:
        raise ValueError("legacy artifact collection receipt requires output refs")
    if source == "qualification" and not qualification_ref:
        raise ValueError("legacy qualification receipt requires a qualification ref")
    return {
        "queue_completion_receipt_id": receipt_id,
        "queue_completion_source": source,
        "queue_output_refs": tuple(output_refs),
        "queue_qualification_receipt_ref": qualification_ref,
        "queue_evidence_ceiling": _first_string(receipt, "evidence_ceiling")
        or "output_collection_only",
    }


def _legacy_output_refs(
    values: object,
    workflow_id: str,
    recipe_id: str,
    stage_id: str,
    attempt_id: str,
) -> tuple[OutputRef, ...]:
    if values is None:
        return ()
    if not isinstance(values, (list, tuple)):
        raise ValueError("legacy output refs are invalid")
    refs: list[OutputRef] = []
    for value in values:
        if not isinstance(value, Mapping):
            raise ValueError("legacy output ref must be an object")
        item = dict(value)
        item.setdefault("workflow_id", workflow_id)
        item.setdefault("recipe_id", recipe_id)
        item.setdefault("stage_id", stage_id)
        item.setdefault("attempt_id", attempt_id)
        if "sha256" not in item:
            for alias in ("output_hash", "content_sha256", "sha256_hex"):
                if alias in item:
                    item["sha256"] = item.pop(alias)
                    break
        refs.append(OutputRef.model_validate(item))
    return tuple(refs)


def _legacy_input_refs(values: object) -> tuple[OutputRef, ...]:
    if values is None:
        return ()
    if not isinstance(values, (list, tuple)):
        raise ValueError("legacy input refs are invalid")
    refs: list[OutputRef] = []
    for value in values:
        if not isinstance(value, Mapping):
            raise ValueError("legacy input ref must be a producer-bound object")
        item = dict(value)
        if "sha256" not in item:
            for alias in ("output_hash", "content_sha256", "sha256_hex"):
                if alias in item:
                    item["sha256"] = item.pop(alias)
                    break
        refs.append(OutputRef.model_validate(item))
    return tuple(refs)


def _legacy_input_identity(value: object) -> dict[str, dict[str, Any]]:
    """Keep only hash/byte facts when restoring an older receipt payload."""
    if not isinstance(value, Mapping):
        return {}
    identity: dict[str, dict[str, Any]] = {}
    for name, details in value.items():
        if not isinstance(name, str) or not isinstance(details, Mapping):
            continue
        digest = details.get("sha256")
        if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest.lower()):
            continue
        item: dict[str, Any] = {"sha256": digest.lower()}
        byte_count = details.get("bytes")
        if isinstance(byte_count, int) and not isinstance(byte_count, bool) and byte_count > 0:
            item["bytes"] = byte_count
        identity[name] = item
    return identity


def _mapping_from_object(value: object) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        result = dump(mode="python")
        if isinstance(result, Mapping):
            return result
    raise ValueError("payload must be a mapping or model with model_dump")


def _first_string(values: Mapping[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = values.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _first_hash(values: Mapping[str, Any], *keys: str) -> str | None:
    value = _first_string(values, *keys)
    if value is None:
        return None
    return value.lower() if _SHA256_RE.fullmatch(value.lower()) else None


def _require_id(value: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value.strip()):
        raise ValueError("identity values must be non-empty stable tokens")
    return value.strip()


def _require_text(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or any(ord(char) < 32 for char in value):
        raise ValueError(f"{label} must be non-empty printable text")
    return value.strip()


def _optional_id(value: str | None) -> str | None:
    return None if value is None else _require_id(value)


def _require_ref(value: str) -> str:
    if not isinstance(value, str) or not _REF_RE.fullmatch(value.strip()):
        raise ValueError("reference must be a non-empty stable token")
    if any(part == ".." for part in re.split(r"[:/]", value)):
        raise ValueError("reference cannot contain parent traversal")
    return value.strip()


def _optional_ref(value: str | None) -> str | None:
    return None if value is None else _require_ref(value)


def _optional_hash(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.lower()
    if not _SHA256_RE.fullmatch(normalized):
        raise ValueError("hash must be a 64-character hexadecimal digest")
    return normalized


def _optional_token(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or any(ord(char) < 32 for char in value):
        raise ValueError("token values must be non-empty printable strings")
    return value.strip()


def _output_identity(ref: OutputRef) -> tuple[str, str, str, str]:
    return ref.workflow_id, ref.recipe_id, ref.stage_id, ref.attempt_id


def _receipt_ref(ref: OutputRef) -> str:
    return _stage_receipt_ref(ref.workflow_id, ref.recipe_id, ref.stage_id, ref.attempt_id)


def _stage_receipt_ref(workflow_id: str, recipe_id: str, stage_id: str, attempt_id: str) -> str:
    return f"stage-receipt:{workflow_id}:{recipe_id}:{stage_id}:{attempt_id}"


def _single_output_hash(refs: Sequence[OutputRef]) -> str | None:
    return refs[0].sha256 if len(refs) == 1 else None


__all__ = [
    "NextStageHandoff",
    "OutputRef",
    "QualificationCeiling",
    "SideEffectLevel",
    "StageReceipt",
    "StageSpec",
    "WorkflowPlan",
    "WorkflowState",
    "assert_same_stage_attempt",
    "build_next_stage_handoff",
    "output_refs_sha256",
    "resume_waiting_receipt",
    "stage_receipt_from_payload",
    "workflow_plan_from_payload",
]
