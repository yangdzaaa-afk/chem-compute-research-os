"""Local dispatcher domain records over the shared durable-state port."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateStorePort,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
    durable_state_payload_sha256,
)
from chem_compute_core.runner_dispatcher import (
    RUNNER_DISPATCHER_CONTRACT_VERSION,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
    _checked_submission_run_id,
)

DISPATCH_STATE_VERSION = "chem_compute_core.local_runner_dispatch_state.v1"
DispatchOutcome = RunnerDispatchReceipt | RunnerDispatchFailure


def _json_identity(model: BaseModel | None) -> str | None:
    """Use the original state hash's JSON semantics, including nested types."""
    return (
        durable_state_payload_sha256(model.model_dump(mode="json")) if model is not None else None
    )


class DispatchEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request: RunnerDispatchRequest
    outcome: DispatchOutcome | None = None

    @model_validator(mode="after")
    def validate_binding(self) -> DispatchEntry:
        request, outcome = self.request, self.outcome
        if request.contract_version != RUNNER_DISPATCHER_CONTRACT_VERSION:
            raise ValueError("dispatch request contract mismatch")
        if outcome is not None:
            if (
                outcome.contract_version != RUNNER_DISPATCHER_CONTRACT_VERSION
                or outcome.task_id != request.task_id
                or outcome.engine_family != request.engine_family
                or outcome.runner_profile_ref != request.runner_profile_ref
            ):
                raise ValueError("dispatch outcome binding mismatch")
            if isinstance(outcome, RunnerDispatchReceipt):
                _checked_submission_run_id(outcome.run_id)
                if (
                    outcome.dispatch_claim_id != request.dispatch_claim_id
                    or outcome.queue_task_spec_sha256 != request.queue_task_spec_sha256
                ):
                    raise ValueError("dispatch claim or queue spec binding mismatch")
            elif outcome.failure_kind != "submission_rejected" or outcome.retryable:
                raise ValueError("only definite pre-submit rejection can close a failed intent")
        return self


class DispatchSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    target_environment: str = Field(min_length=1)
    entries: dict[str, DispatchEntry] = Field(default_factory=dict, max_length=10_000)

    @model_validator(mode="after")
    def validate_entries(self) -> DispatchSnapshot:
        runs = set()
        for task_id, entry in self.entries.items():
            if task_id != entry.request.task_id:
                raise ValueError("dispatch task identity mismatch")
            if isinstance(entry.outcome, RunnerDispatchReceipt):
                if entry.outcome.run_id in runs:
                    raise ValueError("dispatch run identity conflict")
                runs.add(entry.outcome.run_id)
        return self


def _preserve_prefix(before: DispatchSnapshot, after: DispatchSnapshot) -> None:
    for task_id, entry in before.entries.items():
        current = after.entries.get(task_id)
        if (
            current is None
            or _json_identity(current.request) != _json_identity(entry.request)
            or (
                entry.outcome is not None
                and _json_identity(current.outcome) != _json_identity(entry.outcome)
            )
        ):
            raise ValueError("dispatch saved prefix missing or changed")


class RunnerDispatchJournal:
    """A CAS aggregate; runner registrations and authority remain application-owned."""

    def __init__(
        self, *, store: DurableStateStorePort, namespace: str, target_environment: str
    ) -> None:
        if not isinstance(store, DurableStateStorePort):
            raise ValueError("dispatcher requires a DurableStateStorePort")
        self.store = store
        self.key = DurableStateKey(scope="core.runner_dispatcher", entity_id=namespace)
        self.empty = DispatchSnapshot(target_environment=target_environment)
        self._known = self.empty

    def read(self) -> tuple[int, DispatchSnapshot]:
        raw = self.store.read(self.key)
        revision, snapshot = 0, self.empty.model_copy(deep=True)
        if raw is not None:
            record = DurableStateRecord.model_validate_json(raw.model_dump_json())
            if record.key != self.key or record.schema_ref != DISPATCH_STATE_VERSION:
                raise ValueError("dispatch state identity or schema mismatch")
            revision = record.revision
            snapshot = DispatchSnapshot.model_validate(record.payload)
        if snapshot.target_environment != self.empty.target_environment:
            raise ValueError("dispatch target environment mismatch")
        _preserve_prefix(self._known, snapshot)
        self._known = snapshot.model_copy(deep=True)
        return revision, snapshot

    def existing(self, request: RunnerDispatchRequest) -> DispatchEntry | None:
        _, snapshot = self.read()
        entry = snapshot.entries.get(request.task_id)
        if entry is not None and durable_state_payload_sha256(
            entry.request.model_dump(mode="json", exclude={"requested_at"})
        ) != durable_state_payload_sha256(
            request.model_dump(mode="json", exclude={"requested_at"})
        ):
            raise ValueError("dispatch request conflicts with saved intent")
        return entry

    def reserve(self, request: RunnerDispatchRequest) -> bool:
        for _ in range(4):
            revision, snapshot = self.read()
            if request.task_id in snapshot.entries:
                return False
            entries = {**snapshot.entries, request.task_id: DispatchEntry(request=request)}
            if self._write(
                revision,
                snapshot.model_copy(update={"entries": entries}),
                task_id=request.task_id,
                exclusive=True,
            ):
                return True
        raise RuntimeError("dispatch intent contention; reconcile before retrying")

    def complete(self, request: RunnerDispatchRequest, outcome: DispatchOutcome) -> None:
        for _ in range(4):
            revision, snapshot = self.read()
            entry = snapshot.entries.get(request.task_id)
            if entry is None or _json_identity(entry.request) != _json_identity(request):
                raise ValueError("dispatch original intent missing or changed")
            if entry.outcome is not None:
                if _json_identity(entry.outcome) != _json_identity(outcome):
                    raise ValueError("dispatch outcome conflict")
                return
            entries = {
                **snapshot.entries,
                request.task_id: entry.model_copy(update={"outcome": outcome}),
            }
            if self._write(
                revision,
                snapshot.model_copy(update={"entries": entries}),
                task_id=request.task_id,
                exclusive=False,
            ):
                return
        raise RuntimeError("dispatch result contention; reconcile before retrying")

    def route(self, run_id: str) -> DispatchEntry:
        _checked_submission_run_id(run_id)
        _, snapshot = self.read()
        for entry in snapshot.entries.values():
            if isinstance(entry.outcome, RunnerDispatchReceipt) and entry.outcome.run_id == run_id:
                return entry
        raise ValueError(f"Run {run_id} not found")

    def _write(
        self, revision: int, snapshot: DispatchSnapshot, *, task_id: str, exclusive: bool
    ) -> bool:
        snapshot = DispatchSnapshot.model_validate_json(snapshot.model_dump_json())
        payload = snapshot.model_dump(mode="json")
        raw = self.store.compare_and_set(
            DurableStateWriteRequest(
                key=self.key,
                schema_ref=DISPATCH_STATE_VERSION,
                expected_revision=revision,
                payload=payload,
                recorded_at=datetime.now(UTC),
            )
        )
        receipt = DurableStateWriteReceipt.model_validate_json(raw.model_dump_json())
        if receipt.status == DurableStateWriteStatus.CONFLICT:
            return False
        if exclusive and receipt.status == DurableStateWriteStatus.IDEMPOTENT_REPLAY:
            return False
        expected_status = (
            DurableStateWriteStatus.CREATED if revision == 0 else DurableStateWriteStatus.UPDATED
        )
        if receipt.status != DurableStateWriteStatus.IDEMPOTENT_REPLAY and (
            receipt.status != expected_status or receipt.current_revision != revision + 1
        ):
            raise ValueError("dispatch state write status mismatch")
        if (
            receipt.record is None
            or receipt.record.key != self.key
            or receipt.record.schema_ref != DISPATCH_STATE_VERSION
            or receipt.record.payload_sha256 != durable_state_payload_sha256(payload)
        ):
            raise ValueError("dispatch state write receipt mismatch")
        current_revision, current = self.read()
        _preserve_prefix(snapshot, current)
        if current_revision < receipt.current_revision or _json_identity(
            current.entries[task_id]
        ) != _json_identity(snapshot.entries[task_id]):
            raise ValueError("dispatch state readback mismatch")
        return True
